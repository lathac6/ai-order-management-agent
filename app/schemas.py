from pydantic import BaseModel
class OrderCreate(BaseModel):
    customer_name: str
    product_name: str
    amount: float
class RefundCreate(BaseModel):
    reason: str
class EscalationCreate(BaseModel):
    issue: str
    priority: str = "medium"