"""
Pydantic models for enterprise order-to-bill entities.
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field
from enum import Enum


class CustomerSegment(str, Enum):
    ENTERPRISE = "enterprise"
    MID_MARKET = "mid_market"
    SMB = "smb"


class OrderChannel(str, Enum):
    WEB = "web"
    AFFILIATE = "affiliate"
    INTERNAL = "internal"


class OrderStatus(str, Enum):
    PENDING = "pending"
    SUBMITTED = "submitted"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ProvisioningStatus(str, Enum):
    SUBMITTED = "submitted"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


class ContractStatus(str, Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    TERMINATED = "terminated"
    PENDING = "pending"


class InvoiceStatus(str, Enum):
    DRAFT = "draft"
    ISSUED = "issued"
    PAID = "paid"
    OVERDUE = "overdue"
    CANCELLED = "cancelled"


class PaymentStatus(str, Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    REFUNDED = "refunded"


class PaymentMethod(str, Enum):
    CREDIT_CARD = "credit_card"
    ACH = "ach"
    WIRE = "wire"
    CHECK = "check"


class TicketCategory(str, Enum):
    BILLING = "billing"
    PROVISIONING = "provisioning"
    TECHNICAL = "technical"
    ACCOUNT = "account"


class TicketSeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TicketStatus(str, Enum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CLOSED = "closed"


class ResolutionCode(str, Enum):
    RESOLVED = "resolved"
    WORKAROUND = "workaround"
    DUPLICATE = "duplicate"
    CANCELLED = "cancelled"


# Core Entity Models
class Customer(BaseModel):
    customer_id: str
    legal_name: str
    tax_id: Optional[str] = None
    segment: CustomerSegment
    state: str
    created_at: datetime


class Plan(BaseModel):
    plan_id: str
    plan_name: str
    monthly_mrc: float
    setup_fee: float
    is_premier: bool
    is_ssp: bool


class Contract(BaseModel):
    contract_id: str
    customer_id: str
    start_date: datetime
    end_date: Optional[datetime]
    plan_id: str
    status: ContractStatus
    terms: str


class Order(BaseModel):
    order_id: str
    customer_id: str
    channel: OrderChannel
    created_at: datetime
    status: OrderStatus
    contract_id: Optional[str] = None


class OrderItem(BaseModel):
    order_item_id: str
    order_id: str
    sku: str
    quantity: int
    unit_price: float
    discount_pct: float = 0.0


class ProvisioningEvent(BaseModel):
    event_id: str
    order_id: str
    event_ts: datetime
    status: ProvisioningStatus
    error_code: Optional[str] = None


class Invoice(BaseModel):
    invoice_id: str
    customer_id: str
    period_start: datetime
    period_end: datetime
    subtotal: float
    tax: float
    total: float
    status: InvoiceStatus


class Payment(BaseModel):
    payment_id: str
    invoice_id: str
    paid_at: datetime
    amount: float
    method: PaymentMethod
    status: PaymentStatus
    failure_reason: Optional[str] = None


class Ticket(BaseModel):
    ticket_id: str
    customer_id: str
    created_at: datetime
    category: TicketCategory
    severity: TicketSeverity
    linked_order_id: Optional[str] = None
    linked_invoice_id: Optional[str] = None
    status: TicketStatus
    resolved_at: Optional[datetime] = None
    resolution_code: Optional[ResolutionCode] = None

