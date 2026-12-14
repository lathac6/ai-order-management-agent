def check_refund_eligibility(order):
    if order.payment_status != "paid":
        return {
            "eligible": False,
            "reason": "Payment is not completed"
        }
    if order.status != "delivered":
        return {
            "eligible": False,
            "reason": "Order is not delivered yet"
        }

    return {
        "eligible": True,
        "reason": "Order is eligible for refund"
    }