"""仅用于本项目模拟店铺；无理由退货与质量售后分开处理。"""
from datetime import date, datetime
from zoneinfo import ZoneInfo

POLICY_ID = "RETURN-001"


def today():
    return datetime.now(ZoneInfo("Asia/Shanghai")).date()


def evaluate_return(order, product, as_of=None):
    as_of = as_of or today()
    result = {"policy_id": POLICY_ID, "as_of": as_of.isoformat(), "eligible": None}
    if order["status"] != "delivered":
        return {**result, "reason": "订单尚未签收，请查询取消订单或物流流程，不能直接按已签收退货处理。"}
    delivered = order["delivered_at"]
    if isinstance(delivered, str):
        delivered = date.fromisoformat(delivered)
    if delivered is None or delivered > as_of:
        return {**result, "reason": "签收日期缺失或异常，需要人工核实。"}
    elapsed = (as_of - delivered).days
    result["days_since_delivery"] = elapsed
    if product["customized"]:
        return {**result, "eligible": False, "reason": "该商品为定制商品，不支持本店模拟的七天无理由退货。"}
    if elapsed > 7:
        return {**result, "eligible": False, "reason": f"已签收 {elapsed} 天，超过本店七天无理由退货期限。"}
    if order["item_condition"] == "unknown" or order["tags_intact"] is None:
        return {**result, "reason": "请确认是否未穿洗、无损坏且吊牌完整，确认后才能判断。"}
    if order["item_condition"] != "new" or not order["tags_intact"]:
        return {**result, "eligible": False, "reason": "已穿洗、损坏或吊牌不完整，不满足模拟无理由退货条件。"}
    return {**result, "eligible": True, "reason": "签收不超过七天，未穿洗、无损坏且吊牌完整，满足模拟无理由退货条件。"}
