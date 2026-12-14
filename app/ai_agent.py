from google import genai
import os
from dotenv import load_dotenv
from app.database import SessionLocal
from app.models import Order, RefundRequest, SupportEscalation
from app.refunds import check_refund_eligibility
from google.genai import types

load_dotenv()

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)

def understand_customer_message(message: str):
    response = client.models.generate_content(model='gemini-3.7-flash',
                                              contents=f"""
        You are an AI assistant for an e-commerce order management system.
        Understand the customer's request and explain what action they need.
        Customer message: {message}
        """)
    return response.text

def get_order_status(order_id:int):
    db = SessionLocal()
    try:
        order = db.query(Order).filter(Order.id==order_id).first()
        if order is None:
            return {"found":False,"message":"Order not found"}
        return {"found":True,"order_id":order.id,
                "customer_name":order.customer_name,
                "product_name":order.product_name,
                "order_status":order.status}
    finally:
        db.close()
        
def get_refund_eligibility(order_id: int):
    db = SessionLocal()
    try:
        order = db.query(Order).filter(
            Order.id == order_id
        ).first()
        if order is None:
            return {
                "found": False,
                "message": "Order not found"
            }
        result = check_refund_eligibility(order)
        return {
            "order_id": order.id,
            **result
        }
    finally:
        db.close()
        
ORDER_TOOLS = [
    types.Tool(
        function_declarations=[
            types.FunctionDeclaration(
                name="get_order_status",
                description="Get order details and current status.",
                parameters_json_schema={
                    "type": "object",
                    "properties": {
                        "order_id": {"type": "integer"}
                    },
                    "required": ["order_id"]
                }
            ),
            types.FunctionDeclaration(
                name="get_refund_eligibility",
                description="Check whether an order is eligible for a refund.",
                parameters_json_schema={
                    "type": "object",
                    "properties": {
                        "order_id": {"type": "integer"}
                    },
                    "required": ["order_id"]
                }
            ),
            types.FunctionDeclaration(
                name="create_refund_request",
                description=(
                    "Create a refund request when the customer explicitly "
                    "asks to submit or request a refund."
                ),
                parameters_json_schema={
                    "type": "object",
                    "properties": {
                        "order_id": {
                            "type": "integer"
                        },
                        "reason": {
                            "type": "string"
                        }
                    },
                    "required": ["order_id", "reason"]
                }
            ),
            types.FunctionDeclaration(
                name="create_escalation_request",
                description=(
                    "Create a support escalation when a customer reports "
                    "a serious order-related problem."
                ),
                parameters_json_schema={
                    "type": "object",
                    "properties": {
                        "order_id": {"type": "integer"},
                        "issue": {"type": "string"},
                        "priority": {
                            "type": "string",
                            "enum": ["low", "medium", "high"]
                        }
                    },
                    "required": ["order_id", "issue"]
                }
            )
        ]
    )
]
def execute_agent_tool(response):
    if not response.function_calls:
        return response.text
    function_call = response.function_calls[0]
    available_functions = {
    "get_order_status": get_order_status,
    "get_refund_eligibility": get_refund_eligibility,
    "create_refund_request": create_refund_request,
    "create_escalation_request": create_escalation_request
    }
    function_name = function_call.name
    function_args = function_call.args
    if function_name not in available_functions:
        return {"error": "Unknown function requested"}
    if function_name == "create_refund_request":
            return {
            "confirmation_required": True,
            "message": "Please confirm before submitting the refund request.",
            "arguments": function_args
        }
    result = available_functions[function_name](**function_args)
    return result

def create_refund_request(order_id: int, reason: str):
    db = SessionLocal()
    try:
        order = db.query(Order).filter(
            Order.id == order_id
        ).first()
        if order is None:
            return {"success": False, "message": "Order not found"}
        eligibility = check_refund_eligibility(order)
        if not eligibility["eligible"]:
            return {
                "success": False,
                "message": eligibility["reason"]
            }
        existing_refund = db.query(RefundRequest).filter(
            RefundRequest.order_id == order_id,
            RefundRequest.status.in_(["requested", "approved"])
        ).first()
        if existing_refund:
            return {
                "success": False,
                "message": "An active refund request already exists"
            }
        new_refund = RefundRequest(order_id=order_id,reason=reason)
        db.add(new_refund)
        db.commit()
        db.refresh(new_refund)
        return {
            "success": True,
            "refund_id": new_refund.id,
            "order_id": new_refund.order_id,
            "status": new_refund.status
        }
    finally:
        db.close()

def create_escalation_request(order_id: int, issue: str, priority: str = "medium"):
    db = SessionLocal()
    try:
        order = db.query(Order).filter(
            Order.id == order_id
        ).first()
        if order is None:
            return {
                "success": False,
                "message": "Order not found"
            }
        if priority not in ["low", "medium", "high"]:
            return {
                "success": False,
                "message": "Invalid priority"
            }
        new_escalation = SupportEscalation(
            order_id=order_id,
            issue=issue,
            priority=priority
        )
        db.add(new_escalation)
        db.commit()
        db.refresh(new_escalation)
        return {
            "success": True,
            "escalation_id": new_escalation.id,
            "order_id": new_escalation.order_id,
            "issue": new_escalation.issue,
            "priority": new_escalation.priority,
            "status": new_escalation.status
        }
    finally:
       db.close()

def ask_agent(message: str):
    response = client.models.generate_content(
        model="gemini-3.7-flash",
        contents=f"""
        You are an AI agent for an e-commerce order management system.

        Your responsibilities:
        1. Check order status when customers ask about their orders.
        2. Check refund eligibility when customers ask whether they can get a refund.
        3. Create a refund request only when customers explicitly ask to submit a refund.
        4. Escalate complaints when customers explicitly request escalation
           or report serious order-related problems.

        Rules:
        - Use the available tools whenever an order-related action is required.
        - Extract the correct order ID from the customer message.
        - Never invent order IDs or order information.
        - If the order ID is missing, ask the customer for it.
        - Never claim an action succeeded unless the tool confirms success.

        Customer message: {message}
        """,
        config=types.GenerateContentConfig(
            tools=ORDER_TOOLS,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(
                disable=True
            )
        )
    )
    return response