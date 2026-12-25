"""
Three AMM models on a USDC (x) / USDT (y) pair.
All amounts in token units; the reference price of both tokens is 1 USD.

Fee conventions (as in the real protocols):
  - Uniswap v2 and Balancer charge the fee on the input amount.
  - Curve charges the fee on the output amount.
In all three, the fee stays in the pool (admin fee = 0), so it accrues to LPs.
"""
from dataclasses import dataclass, replace
import math


# ---------------- Uniswap v2 : x * y = k ----------------
@dataclass
class UniV2:
    x: float
    y: float
    fee: float

    name = "Uniswap v2"

    def spot(self):            # price of x in y (marginal, before fee)
        return self.y / self.x

    def out_x_for_y(self, dx):  # sell dx of x, receive y
        dx_eff = dx * (1 - self.fee)
        return self.y * dx_eff / (self.x + dx_eff)

    def out_y_for_x(self, dy):
        dy_eff = dy * (1 - self.fee)
        return self.x * dy_eff / (self.y + dy_eff)

    def swap_x(self, dx):
        dy = self.out_x_for_y(dx)
        return replace(self, x=self.x + dx, y=self.y - dy), dy

    def swap_y(self, dy):
        dx = self.out_y_for_x(dy)
        return replace(self, x=self.x - dx, y=self.y + dy), dx


# ---------------- Curve StableSwap (n = 2) ----------------
# Invariant (Egorov 2019):  A n^n S + D = A D n^n + D^{n+1} / (n^n P)
# with n = 2, S = x + y, P = x * y.
def curve_D(x, y, A):
    n = 2
    S = x + y
    if S == 0:
        return 0.0
    Ann = A * n ** n
    D = S
    for _ in range(255):
        D_P = D ** 3 / (n ** n * x * y)
        D_prev = D
        D = (Ann * S + D_P * n) * D / ((Ann - 1) * D + (n + 1) * D_P)
        if abs(D - D_prev) <= 1e-12 * D:
            break
    return D


def curve_y(x_new, D, A):
    """Solve the invariant for the other balance given x_new."""
    n = 2
    Ann = A * n ** n
    c = D ** 3 / (n ** n * x_new * Ann)
    b = x_new + D / Ann
    y = D
    for _ in range(255):
        y_prev = y
        y = (y * y + c) / (2 * y + b - D)
        if abs(y - y_prev) <= 1e-12 * D:
            break
    return y


@dataclass
class Curve:
    x: float
    y: float
    fee: float
    A: float

    name = "Curve StableSwap"

    def D(self):
        return curve_D(self.x, self.y, self.A)

    def spot(self):
        # implicit differentiation of F(x,y) = 4A(x+y) + D - 4AD - D^3/(4xy)
        D = self.D()
        Fx = 4 * self.A + D ** 3 / (4 * self.x ** 2 * self.y)
        Fy = 4 * self.A + D ** 3 / (4 * self.x * self.y ** 2)
        return Fx / Fy  # price of x in units of y

    def out_x_for_y(self, dx):
        D = self.D()
        y_new = curve_y(self.x + dx, D, self.A)
        dy = self.y - y_new
        return dy * (1 - self.fee)

    def out_y_for_x(self, dy):
        D = self.D()
        x_new = curve_y(self.y + dy, D, self.A)   # symmetric invariant
        dx = self.x - x_new
        return dx * (1 - self.fee)

    def swap_x(self, dx):
        out = self.out_x_for_y(dx)
        return replace(self, x=self.x + dx, y=self.y - out), out

    def swap_y(self, dy):
        out = self.out_y_for_x(dy)
        return replace(self, x=self.x - out, y=self.y + dy), out


# ---------------- Balancer weighted pool ----------------
# Invariant V = x^wx * y^wy ; spot price of x in y = (y/wy)/(x/wx)
@dataclass
class Balancer:
    x: float
    y: float
    fee: float
    wx: float
    wy: float

    name = "Balancer 80/20"

    def spot(self):
        return (self.y / self.wy) / (self.x / self.wx)

    def out_x_for_y(self, dx):
        dx_eff = dx * (1 - self.fee)
        return self.y * (1 - (self.x / (self.x + dx_eff)) ** (self.wx / self.wy))

    def out_y_for_x(self, dy):
        dy_eff = dy * (1 - self.fee)
        return self.x * (1 - (self.y / (self.y + dy_eff)) ** (self.wy / self.wx))

    def swap_x(self, dx):
        out = self.out_x_for_y(dx)
        return replace(self, x=self.x + dx, y=self.y - out), out

    def swap_y(self, dy):
        out = self.out_y_for_x(dy)
        return replace(self, x=self.x - out, y=self.y + dy), out


# ---------------- arbitrage ----------------
def golden_max(f, lo, hi, iters=200):
    g = (math.sqrt(5) - 1) / 2
    a, b = lo, hi
    c = b - g * (b - a)
    d = a + g * (b - a)
    fc, fd = f(c), f(d)
    for _ in range(iters):
        if fc > fd:
            b, d, fd = d, c, fc
            c = b - g * (b - a)
            fc = f(c)
        else:
            a, c, fc = c, d, fd
            d = a + g * (b - a)
            fd = f(d)
    return (a + b) / 2


def arbitrage(pool, px, py=1.0):
    """One profit-maximising arbitrageur trades against the pool at external
    prices px (USDC) and py (USDT).  No gas, no CEX fee, infinite external depth.
    Returns (new_pool, direction, amount_in, amount_out, profit_usd)."""
    # Is it profitable to sell x into the pool?  marginal out per x = spot*(1-fee)
    eps = 1e-6
    sell_x_gain = pool.out_x_for_y(eps) / eps * py - px
    sell_y_gain = pool.out_y_for_x(eps) / eps * px - py
    if sell_x_gain > 0:
        def prof(dx):
            return pool.out_x_for_y(dx) * py - dx * px
        hi = pool.y * 50  # generous upper bound on x input
        # find a bracket where profit becomes negative-ish
        dx = golden_max(prof, 0.0, hi)
        newp, out = pool.swap_x(dx)
        return newp, "sell USDC", dx, out, prof(dx)
    if sell_y_gain > 0:
        def prof(dy):
            return pool.out_y_for_x(dy) * px - dy * py
        hi = pool.x * 50
        dy = golden_max(prof, 0.0, hi)
        newp, out = pool.swap_y(dy)
        return newp, "sell USDT", dy, out, prof(dy)
    return pool, "none", 0.0, 0.0, 0.0


def value(pool, px, py=1.0):
    return pool.x * px + pool.y * py
