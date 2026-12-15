"""The sales clerk who reads what customers send and enters it in the order book.

Until an order is entered the company does not know of it, whatever the customer has sent.
"""

from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class OrderMail:
    case: str  # the sales order, or the enquiry, it is about
    written: datetime
    due: date  # the first day it gets looked at
    overlooked: bool  # read, and nothing done about it
    enquiry: bool = False  # a request for a quotation, not an order
