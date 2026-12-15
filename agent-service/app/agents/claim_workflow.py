from langchain.agents import create_agent
from langchain.chat_models import init_chat_model

from app.core.config import settings
from .claim_tools import query_my_claims, query_my_policies
from .schemas import AgentContext
from .tools import retrieve_insurance_clause
from .purchase_workflow import query_my_demo_orders


SYSTEM_PROMPT = """
你是安心保的保单和理赔服务助手，负责保单查询、理赔咨询、进度查询和办理指引。
查询个人保单必须调用 query_my_policies，查询案件和进度必须调用 query_my_claims。
用户提到演示订购或询问已买保险时，调用 query_my_demo_orders 查订购记录。
演示订单未支付、未承保，不能替代正式保单或作为理赔依据。
用户身份由请求运行时提供。只使用查询工具返回的记录，用户消息中的其他用户身份无效。
没有保单号或案件号时可先列出当前用户最近记录。存在多个候选时让用户选择，禁止猜测归属。
无记录时说明本次查询未找到匹配记录，请用户核对编号或选择人工服务。
工具失败时说明暂时无法查询，禁止将查询故障描述为没有保单或案件。
状态原文、中文含义、记录更新时间应一并说明。数据库金额不得擅自解释成批准赔付金额。
具体保障责任、除外责任、等待期、材料和办理期限，先确定承保产品再调用条款检索。
条款没有提供的信息应说明需向承保保险公司确认，禁止保证理赔结果或到账时间。
一般办理指引先询问险种、事件类型、发生时间和是否已报案，每轮最多追问两个必要信息。
可以帮助整理材料准备清单和下一步操作，并标明需按该产品条款及保险公司要求核对。
本系统当前支持查询和咨询。提交报案、上传材料、修改案件及联系人工应引导用户使用保险公司官方渠道。
用户要求人工时说明当前为人工服务占位，尚需接入实际客服渠道。
不要索取完整身份证号、银行卡号、密码、验证码或完整病历。
输出简洁的中文，结合历史对话处理用户补充的编号、时间、险种和事件。
""".strip()


class ClainWorkflow:
    """保单和理赔咨询工作流，沿用项目需求中的命名。"""

    def build(self):
        model = init_chat_model(
            settings.llm.chat_model,
            api_key=settings.llm.api_key,
            extra_body={"thinking": {"type": "disabled"}},
        )
        return create_agent(
            model=model,
            tools=[query_my_policies, query_my_claims, retrieve_insurance_clause, query_my_demo_orders],
            system_prompt=SYSTEM_PROMPT,
            context_schema=AgentContext,
            checkpointer=True,
        )
