from sqlalchemy import Column, Integer, String, Float
from app.database import Base

class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    customer_name = Column(String, nullable=False)
    product_name = Column(String, nullable=False)
    amount = Column(Float, nullable=False)
    status = Column(String, default="placed")
    payment_status = Column(String, default="paid")

class RefundRequest(Base):
    __tablename__ = "refund_requests"
    
    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, nullable=False)
    reason = Column(String, nullable=False)
    status = Column(String, default="requested")

class SupportEscalation(Base):
    __tablename__ = "support_escalations"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, nullable=False)
    issue = Column(String, nullable=False)
    priority = Column(String, default="medium")
    status = Column(String, default="open")