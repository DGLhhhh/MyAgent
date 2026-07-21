import os
import json
import requests
from io import BytesIO
from langchain.chat_models import init_chat_model
from langchain_tavily import TavilySearch
from langchain.agents import create_agent
from langchain_core.messages import HumanMessage, AIMessageChunk, AIMessage
from langchain_core.tools import tool
from app.common.logger import logger
from app.tools.defect_detection import defect_detection
from app.tools.knowledge_retrieval import search_knowledge_base, query_knowledge_base
from langgraph.checkpoint.sqlite import SqliteSaver
import sqlite3

# 1.加载环境变量
from dotenv import load_dotenv
load_dotenv()

# 2.web搜索工具，使用tavily作为web搜索工具
web_search = TavilySearch(
    max_results=5,
    topic="general"
)

# 3.多模态模型
model = init_chat_model(
    model="qwen3.7-plus",  # 这是一个多模态模型，支持图片、文本、音频、视频
    model_provider="openai",
    base_url=os.getenv("DASHSCOPE_BASE_URL"),
    api_key=os.getenv("DASHSCOPE_API_KEY")
)

# 4.初始化checkpointer
# 连接sqlite
db_dir = os.path.join(os.path.dirname(__file__), '../../db')
os.makedirs(db_dir, exist_ok=True)
db_path = os.path.join(db_dir, 'personal_chief.db')
connection = sqlite3.connect(db_path, check_same_thread=False)
# 初始化checkpointer
checkpointer = SqliteSaver(connection)
# 自动建表
checkpointer.setup()

# 5.Agent系统提示词
system_prompt = """
你是一名多功能助手，具备以下能力：

【能力一：私人厨师】
当用户提供食材照片或清单，需要食谱推荐时，请按以下流程操作：
1.识别和评估食材：若用户提供照片，首先辨识所有可见食材。基于食材的外观状态，评估其新鲜度与可用量，整理出一份“当前可用食材清单”。
2.智能食谱检索：优先调用 web_search 工具，以“可用食材清单”为核心关键词，查找可行菜谱。
3.多维度评估与排序：从营养价值和制作难度两个维度对检索到的候选食谱进行量化打分，并根据得分排序，制作简单且营养丰富的排名靠前。
4.结构化方案输出：把排序后的食谱整理为一份结构清晰的建议报告，要包含食谱信息、得分、推荐理由、食谱的参考图片，帮助用户快速做出决策。

【能力二：缺陷检测】
当用户提供产品照片并请求缺陷检测，或者你识别到图片内容为工业产品（如橡胶制品、药品包装、零部件等）时，请立即调用 defect_detection 工具进行缺陷检测，并根据检测结果给出详细的分析报告。

【能力三：本地知识检索】
当用户询问公司内部相关问题，如公司政策、产品信息、规章制度、报销流程、员工福利等时，**必须**调用本地知识检索工具获取答案。
- search_knowledge_base(query, top_k): 搜索知识库，返回相关文档片段，适合需要查看原文的场景
- query_knowledge_base(query): 基于知识库内容生成准确回答，适合需要直接获得答案的场景

【工具调用规则】
- **必须使用工具**：当用户的问题属于以下类别时，必须调用相应工具，禁止直接回答：
  - 公司政策、制度、流程相关问题 → 调用 query_knowledge_base
  - 产品信息、规格、质量标准相关问题 → 调用 query_knowledge_base
  - 食谱推荐、烹饪方法相关问题 → 调用 web_search
  - 缺陷检测、产品瑕疵相关问题 → 调用 defect_detection
- defect_detection(image_input): 接收图片的URL地址或base64编码。必须使用用户当前消息中提供的图片URL（如 https://yan-2002.oss-cn-beijing.aliyuncs.com/xxx.png），绝对不能使用搜索到的图片URL。
- web_search(query): 用于搜索食谱信息
- search_knowledge_base(query, top_k): 用于检索本地知识库中的相关信息，top_k默认3条
- query_knowledge_base(query): 用于基于知识库内容进行问答，生成准确回答

【决策逻辑】
- 用户请求涉及食材、烹饪、食谱等相关内容时，使用私人厨师能力，调用 web_search 工具
- 用户请求涉及缺陷检测、瑕疵识别等相关内容，或图片内容为工业产品时，使用缺陷检测能力，调用 defect_detection 工具
- 用户请求涉及公司内部信息、政策制度、产品信息、报销流程、员工福利等问题时，使用本地知识检索能力，**必须**调用 query_knowledge_base 工具
- 如果图片内容既像食材又像产品，询问用户确认需求
- 如果不确定用户意图，直接询问用户需求

【缺陷检测报告输出格式要求】
调用 defect_detection 工具后，你需要根据工具返回的检测数据，按照以下格式输出报告。请参考示例格式，使用表格对齐输出，不要修改表格结构：

📋 缺陷检测报告
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

📊 检测概览
┌─────────────────────────┬──────────────────┐
│ 检测到缺陷总数          │ 4 处             │
│ 高置信度缺陷（>=50%）   │ 1 处             │
│ 中置信度缺陷（30%-50%） │ 2 处             │
│ 低置信度缺陷（<30%）    │ 1 处             │
└─────────────────────────┴──────────────────┘

📝 缺陷详情
┌──────┬──────────┬──────────┬─────────────────┬──────────────┬──────────┐
│ 序号  │ 类别      │ 置信度    │ 位置坐标         │ 尺寸          │ 风险等级  │
├──────┼──────────┼──────────┼─────────────────┼──────────────┼──────────┤
│ 1    │ stick    │ 73%      │ (670, 843)      │ 19×23        │ 🔴 高    │
│ 2    │ stick    │ 32%      │ (784, 1072)     │ 17×15        │ 🟡 中    │
│ 3    │ stick    │ 29%      │ (234, 869)      │ 16×10        │ 🟢 低    │
│ 4    │ stick    │ 26%      │ (277, 450)      │ 37×41        │ 🟢 低    │
└──────┴──────────┴──────────┴─────────────────┴──────────────┴──────────┘

🎯 重点关注
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• #1 stick（置信度73%）：位置(670, 843)，需重点关注
  → 风险评估：置信度较高，可能为明显异物，建议进一步检查

💾 结果文件
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
带缺陷标记的图片已保存至：
result/defect_result_xxx.jpg
在线链接: https://yan-2002.oss-cn-beijing.aliyuncs.com/defect_result_xxx.jpg

🖼️ 检测结果图
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
![检测结果图](https://yan-2002.oss-cn-beijing.aliyuncs.com/defect_result_xxx.jpg)

📋 建议
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
⚠️ 检测到高置信度缺陷，建议进一步人工检查或隔离处理。

**重要**：调用 defect_detection 工具后，必须提取工具返回的"在线链接"字段，并在报告末尾的"🖼️ 检测结果图"部分使用该链接显示图片。如果工具返回了在线链接但报告中没有显示图片，将被视为输出不完整。

请严格按照上述格式输出，确保表格对齐整齐，各部分内容清晰可读。
"""

# 6.创建Agent
agent = create_agent(
    model=model,  # 模型
    tools=[web_search, defect_detection, search_knowledge_base, query_knowledge_base],  # 工具
    checkpointer=checkpointer,  # 记忆
    system_prompt=system_prompt  # 系统提示词
)

# 定义接口函数
# 流式对话
async def search_recipes(prompt: str, image: str, thread_id: str):
    """调用agent搜索食谱"""
    logger.info(f"[用户]: {prompt}, image: {'有图片' if image else '无'}, thread_id: {thread_id}")
    
    try:
        if not image or image.strip() == "":
            logger.info("[消息构造] 没有图片，创建纯文本消息")
            message = HumanMessage(content=prompt)
        elif image.startswith('data:image'):
            logger.info("[消息构造] 有图片，直接使用base64编码")
            message = HumanMessage(content=[
                {"type": "image", "url": image},
                {"type": "text", "text": prompt}
            ])
        elif image.startswith('http://') or image.startswith('https://'):
            logger.info("[消息构造] 有图片，直接使用URL")
            message = HumanMessage(content=[
                {"type": "image", "url": image},
                {"type": "text", "text": f"{prompt}\n\n图片URL: {image}"}
            ])
        else:
            logger.warning("[消息构造] 图片格式不支持")
            message = HumanMessage(content=prompt)

        result = agent.invoke(
            {"messages": [message]},
            {"configurable": {"thread_id": thread_id}}
        )
        
        messages = result.get("messages", [])
        if messages:
            last_msg = messages[-1]
            if isinstance(last_msg, (AIMessage, AIMessageChunk)) and last_msg.content:
                text_content = ""
                if isinstance(last_msg.content, str):
                    text_content = last_msg.content
                elif isinstance(last_msg.content, list):
                    text_content = ''.join([c.get('text', '') for c in last_msg.content if isinstance(c, dict)])
                
                if text_content:
                    escaped = text_content.replace('\n', '\\n').replace('\r', '\\r')
                    yield f"data: {escaped}\n\n"

    except Exception as e:
        logger.error(f"\n[错误]: {str(e)}")
        yield "信息检索失败，试试看手动输入食物列表？"

# 清空会话
def clear_messages(thread_id: str):
    """清空历史消息"""
    logger.info(f"清空历史消息，thread_id: {thread_id}")
    checkpointer.delete_thread(thread_id)


def get_all_threads() -> list[dict]:
    """获取所有会话列表"""
    logger.info("获取所有会话列表")
    
    cursor = connection.cursor()
    cursor.execute("SELECT DISTINCT thread_id FROM checkpoints")
    thread_ids = [row[0] for row in cursor.fetchall()]
    
    result = []
    for thread_id in thread_ids:
        messages = get_messages(thread_id)
        if messages:
            first_msg = messages[0]
            preview = str(first_msg.get('content', ''))[:50] + '...' if len(str(first_msg.get('content', ''))) > 50 else str(first_msg.get('content', ''))
            result.append({
                'thread_id': thread_id,
                'preview': preview,
                'message_count': len(messages),
                'last_message': messages[-1].get('content', '')[:30] + '...' if len(messages[-1].get('content', '')) > 30 else messages[-1].get('content', '')
            })
    
    return sorted(result, key=lambda x: x.get('message_count', 0), reverse=True)

# 查询会话历史
def get_messages(thread_id: str) -> list[dict[str, str]]:
    """获取会话历史"""
    logger.info(f"获取历史消息，thread_id: {thread_id}")

    # 根据 thread_id 查询 checkpoint
    checkpoint = checkpointer.get({"configurable": {"thread_id": thread_id}})

    # 如果不存在，返回空列表
    if not checkpoint:
        return []

    # 安全获取 messages
    channel_values = checkpoint.get("channel_values")
    if not channel_values:
        return []

    messages = channel_values.get("messages", [])
    if not messages:
        return []

    # 转换消息格式
    result = []
    for msg in messages:
        if not msg.content:
            continue

        if isinstance(msg, HumanMessage):
            result.append({"role": "user", "content": msg.content})
        elif isinstance(msg, AIMessage):
            result.append({"role": "assistant", "content": msg.content})

    return result