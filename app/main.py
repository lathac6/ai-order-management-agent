from fastapi import FastAPI, Depends, HTTPException
from app.database import engine, Base, get_db
from app import models
from sqlalchemy.orm import Session
from app.models import Order, RefundRequest, SupportEscalation
from app.schemas import OrderCreate,  RefundCreate, EscalationCreate
app = FastAPI(title="AI Order Management Agent") 
from app.refunds import check_refund_eligibility
from pydantic import BaseModel
from app.ai_agent import ask_agent, execute_agent_tool, create_refund_request,  create_escalation_request
# Create database tables
Base.metadata.create_all(bind=engine)

@app.get("/")
def home():
    return {"message": "AI Order Management Agent is running"}

@app.post("/orders/")
def create_order(order: OrderCreate, db: Session = Depends(get_db)):

    new_order = Order(
        customer_name=order.customer_name,
        product_name=order.product_name,
        amount=order.amount
    )

    db.add(new_order)
    db.commit()
    db.refresh(new_order)

    return new_order

@app.get("/orders/")
def get_all_orders(db: Session = Depends(get_db)):

    orders = db.query(Order).all()

    return orders

@app.get("/orders/{order_id}")
def get_order_by_id(order_id: int, db: Session = Depends(get_db)):

    order = db.query(Order).filter(Order.id == order_id).first()

    if order is None:
        return {"message": "Order not found"}

    return order

@app.patch("/orders/{order_id}")
def update_order_status(order_id: int,status: str,db: Session = Depends(get_db)):

    order = db.query(Order).filter(Order.id==order_id).first()
    if order is None:
       raise HTTPException(status_code=404,detail="Order not found")
    order.status = status
    db.commit()
    db.refresh(order)
    return order

@app.get("/orders/{order_id}/refund-eligibility")
def refund_eligibility(order_id: int,db: Session = Depends(get_db)):
    order = db.query(Order).filter(Order.id == order_id).first()
    if order is None:
        raise HTTPException(status_code=404,detail="Order not found")
    result = check_refund_eligibility(order)
    return {"order_id": order.id,**result}

@app.post("/orders/{order_id}/refund")
def create_refund(order_id: int,refund: RefundCreate,db: Session = Depends(get_db)):
    order = db.query(Order).filter(Order.id == order_id).first()
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    eligibility = check_refund_eligibility(order)
    if not eligibility["eligible"]:
        raise HTTPException(status_code=400,detail=eligibility["reason"])
    new_refund = RefundRequest(order_id=order.id,reason=refund.reason)
    db.add(new_refund)
    db.commit()
    db.refresh(new_refund)
    return {
        "message": "Refund request created successfully",
        "refund_id": new_refund.id,
        "order_id": new_refund.order_id,
        "status": new_refund.status
    }

@app.get("/refunds/")
def get_all_refunds(db: Session = Depends(get_db)):
    refunds = db.query(RefundRequest).all()
    return refunds

@app.patch("/refunds/{refund_id}")
def update_refund_status(refund_id: int,status: str,db: Session = Depends(get_db)):
    refund = db.query(RefundRequest).filter(RefundRequest.id == refund_id).first()
    if refund is None:
        raise HTTPException(status_code=404,detail="Refund request not found")
    if status not in ["approved", "rejected"]:
            raise HTTPException(
            status_code=400,
            detail="Invalid refund status"
        )
    refund.status = status
    db.commit()
    db.refresh(refund)

    return {
        "message": "Refund status updated",
        "refund_id": refund.id,
        "status": refund.status
    }

@app.post("/orders/{order_id}/escalate")
def create_escalation(order_id: int,escalation: EscalationCreate,db: Session = Depends(get_db)):
    order = db.query(Order).filter(Order.id == order_id).first()
    if order is None:
        raise HTTPException(status_code=404,detail="Order not found")
    
    new_escalation = SupportEscalation(order_id=order.id,issue=escalation.issue,priority=escalation.priority)
    db.add(new_escalation)
    db.commit()
    db.refresh(new_escalation)
    return {
        "message": "Issue escalated successfully",
        "escalation_id": new_escalation.id,
        "order_id": new_escalation.order_id,
        "priority": new_escalation.priority,
        "status": new_escalation.status
    }

@app.get("/escalations/")
def get_all_escalations(db: Session = Depends(get_db)):
    escalations = db.query(SupportEscalation).all()
    return escalations

class AgentRequest(BaseModel):
    message: str

class RefundConfirmation(BaseModel):
    order_id: int
    reason: str
    confirmed: bool

class EscalationAgentRequest(BaseModel):
    order_id: int
    issue: str
    priority: str = "medium"

pending_refunds = {}
@app.post("/agent/chat")
def agent_chat(request: AgentRequest):
    message = request.message.lower()
    if message in ["yes","yes, confirm","yes, i confirm","i confirm","confirm"]:
        if pending_refunds:
            order_id = next(iter(pending_refunds))
            refund_details = pending_refunds.pop(order_id)
            result = create_refund_request(**refund_details)
            return {
                "customer_message": request.message,
                "agent_result": result
            }
    response = ask_agent(request.message)
    result = execute_agent_tool(response)
    if isinstance(result, dict) and result.get("confirmation_required"):
        order_id = result["arguments"]["order_id"]
        pending_refunds[order_id] = result["arguments"]
    return {
        "customer_message": request.message,
        "agent_result": result
    }

@app.post("/agent/refund/confirm")
def confirm_refund(request: RefundConfirmation):
    if not request.confirmed:
        return {
            "success": False,
            "message": "Refund request was not confirmed."
        }
    result = create_refund_request(
        order_id=request.order_id,
        reason=request.reason
    )
    return result

@app.post("/agent/escalate")
def agent_escalate(request: EscalationAgentRequest):

    result = create_escalation_request(
        order_id=request.order_id,
        issue=request.issue,
        priority=request.priority
    )
    return result