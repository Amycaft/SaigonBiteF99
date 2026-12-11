# Author: 524H0002 (AI-assisted)
"""Domain layer: business rules only (no SQL, no HTML)."""
import math
from dataclasses import dataclass, field
from datetime import date
from typing import List, Optional


def delivery_fee(km):
    """15000 VND up to 3 km, plus 5000 VND for every started extra km."""
    if km <= 3:
        return 15000
    return 15000 + 5000 * math.ceil(km - 3)


@dataclass
class Voucher:
    code: str
    percent: int
    min_subtotal: int
    expires: str  # yyyy-mm-dd

    def discount_for(self, subtotal, today=None):
        today = today or date.today()
        if today.isoformat() > self.expires:
            raise ValueError("Voucher has expired")
        if subtotal < self.min_subtotal:
            raise ValueError("Subtotal is below the voucher minimum")
        return subtotal * self.percent // 100


@dataclass
class OrderLine:
    item_id: int
    quantity: int
    unit_price: int

    def amount(self):
        return self.quantity * self.unit_price


@dataclass
class Order:
    customer_id: int
    hub_id: int
    address: str
    payment_method: str
    lines: List[OrderLine] = field(default_factory=list)
    voucher_code: Optional[str] = None
    subtotal: int = 0
    delivery_fee: int = 0
    discount: int = 0
    total: int = 0
    status: str = "Placed"
    reject_reason: Optional[str] = None
    id: Optional[int] = None

    def price(self, km, voucher=None):
        self.subtotal = sum(line.amount() for line in self.lines)
        self.delivery_fee = delivery_fee(km)
        if voucher is not None:
            self.discount = voucher.discount_for(self.subtotal)
            self.voucher_code = voucher.code
        else:
            self.discount = 0
            self.voucher_code = None
        self.total = self.subtotal + self.delivery_fee - self.discount

    def confirm(self):
        if self.status != "Placed":
            raise ValueError("Only a Placed order can be confirmed")
        self.status = "Confirmed"

    def reject(self, reason):
        if self.status != "Placed":
            raise ValueError("Only a Placed order can be rejected")
        if not reason or not str(reason).strip():
            raise ValueError("A reject reason is required")
        self.status = "Rejected"
        self.reject_reason = str(reason).strip()
