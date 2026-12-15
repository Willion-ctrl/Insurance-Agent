from langchain_core.messages import AIMessage

from .schemas import InsuranceAgentState


def human_handoff_node(state: InsuranceAgentState):
    return {"messages": [AIMessage(content=(
        "已进入转人工服务入口。当前为人工服务占位，尚未接入客服队列。"
        "你可以通过保单载明的保险公司官方客服渠道联系人工。"
        "请简要说明需要协助的事项，例如保单查询、理赔材料或案件进度，我可以先帮你整理。"
    ))]}


def fallback_node(state: InsuranceAgentState):
    if state.get("routing_error"):
        content = "智能识别服务暂时不可用，请稍后重试。你也可以明确输入“查保单”“查理赔进度”或“转人工”。"
    else:
        content = (
            "请补充你想办理的事项，例如“查看我的保单”“查询理赔进度”"
            "“了解理赔材料”或“推荐保险”。如果是在继续刚才的问题，请说明对应产品或事项。"
        )
    return {"messages": [AIMessage(content=content)]}


def service_help_node(state: InsuranceAgentState):
    return {"messages": [AIMessage(content=(
        "我可以协助你了解和推荐保险、查询自己的保单、查询理赔案件进度，"
        "以及梳理理赔材料和办理步骤。你想先了解哪一项？"
        "也支持演示订购和跨会话查询订购记录，演示订购未支付、未承保。"
        "也可以输入“转人工”查看人工服务指引。"
    ))]}
