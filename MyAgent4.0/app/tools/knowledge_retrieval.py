"""
本地知识库检索工具 - RAG实现原理

核心流程：
1. 文档加载 → 2. 文本分割 → 3. 向量嵌入 → 4. 向量存储(Chroma)
5. 检索(相似性搜索) → 6. 生成回答(RAG)

技术栈：
- LangChain: 框架基础
- Chroma: 本地向量数据库
- DashScope: 阿里大模型嵌入服务
- qwen3.7-plus: 多模态问答生成模型
"""

import os
import re
import json
from typing import Any, Optional, List
import dashscope
from dotenv import load_dotenv
load_dotenv()
dashscope.api_key = os.getenv("DASHSCOPE_API_KEY")
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import Chroma
from langchain_community.document_loaders import DirectoryLoader, TextLoader
from langchain_core.tools import tool
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnablePassthrough
from langchain_core.embeddings import Embeddings

# 知识库目录：存放原始文档(txt文件)
knowledge_base_dir = os.path.join(os.path.dirname(__file__), '../../knowledge_base')
# 向量库目录：存放Chroma向量数据库文件
vector_db_dir = os.path.join(os.path.dirname(__file__), '../../db/chroma')


class DashScopeEmbeddingAdapter(Embeddings):
    """
    DashScope嵌入适配器 - 将文本转为向量
    
    原理：调用阿里DashScope的text-embedding-v1模型，将文本转换为1024维向量
    实现LangChain的Embeddings接口，供Chroma向量库调用
    """
    def __init__(self, model: str = "text-embedding-v1"):
        self.model = model

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """批量嵌入：将多个文本转为向量列表"""
        results = []
        for text in texts:
            response = dashscope.TextEmbedding.call(
                model=self.model,
                input=text
            )
            if response.status_code == 200 and response.output:
                embeddings = response.output.get('embeddings', [])
                if embeddings:
                    results.append(embeddings[0].get('embedding', [0.0] * 1024))
                else:
                    results.append([0.0] * 1024)
            else:
                results.append([0.0] * 1024)
        return results

    def embed_query(self, text: str) -> List[float]:
        """单条嵌入：将查询文本转为向量，用于相似性搜索"""
        response = dashscope.TextEmbedding.call(
            model=self.model,
            input=text
        )
        if response.status_code == 200 and response.output:
            embeddings = response.output.get('embeddings', [])
            if embeddings:
                return embeddings[0].get('embedding', [0.0] * 1024)
        return [0.0] * 1024


# 创建嵌入实例，全局共享
embeddings = DashScopeEmbeddingAdapter()

# RAG问答专用大模型实例（延迟加载，首次调用时创建并缓存）
_rag_llm = None


def get_rag_llm():
    """
    延迟加载大模型实例（懒加载）
    
    原理：只在第一次调用时创建模型实例，后续调用直接返回缓存的实例
    好处：避免模块加载时的初始化问题，节省内存和启动时间
    """
    global _rag_llm
    if _rag_llm is None:
        from langchain.chat_models import init_chat_model
        _rag_llm = init_chat_model(
            model="qwen3.7-plus",
            model_provider="openai",
            base_url=os.getenv("DASHSCOPE_BASE_URL"),
            api_key=os.getenv("DASHSCOPE_API_KEY")
        )
    return _rag_llm


def load_knowledge_base():
    """
    加载知识库并构建向量库
    
    流程：
    1. 检查向量库目录是否已有数据，有则直接加载
    2. 无则从knowledge_base目录加载txt文档
    3. 使用递归字符分割器将文档切分为500字片段(重叠50字)
    4. 将片段转为向量存入Chroma数据库
    """
    os.makedirs(knowledge_base_dir, exist_ok=True)
    os.makedirs(vector_db_dir, exist_ok=True)

    # 向量库已存在，直接加载
    if os.listdir(vector_db_dir):
        vectorstore = Chroma(persist_directory=vector_db_dir, embedding_function=embeddings)
        return vectorstore

    # 加载文档：遍历knowledge_base目录下所有txt文件
    loader = DirectoryLoader(
        knowledge_base_dir,
        glob="**/*.txt",
        loader_cls=TextLoader
    )

    try:
        docs = loader.load()
    except Exception:
        return None

    if not docs:
        return None

    # 文本分割：按段落、句子切分，保证语义完整性
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,      # 每个片段500字符
        chunk_overlap=50,    # 相邻片段重叠50字符
        length_function=len,
        separators=["\n\n", "\n", "。", "！", "？", "；", "，", "、", " ", ""]
    )

    splits = text_splitter.split_documents(docs)
    
    # 创建向量库：将分割后的文本转为向量并存入Chroma
    vectorstore = Chroma.from_documents(
        documents=splits,
        embedding=embeddings,
        persist_directory=vector_db_dir
    )
    vectorstore.persist()
    return vectorstore


# 模块加载时执行，构建/加载向量库
vectorstore = load_knowledge_base()


@tool
def search_knowledge_base(query: str, top_k: Optional[int] = 3) -> str:
    """
    搜索知识库 - 返回相关文档片段
    
    原理：将用户查询转为向量，在Chroma中进行相似性搜索，返回top_k个最相关的文档片段
    适用场景：需要查看原文、多个相关结果的情况
    """
    global vectorstore

    if vectorstore is None:
        return "知识库为空，请先在 knowledge_base 目录下添加文档。"

    try:
        # 创建检索器，设置返回数量
        retriever = vectorstore.as_retriever(search_kwargs={"k": top_k})
        # 执行检索
        docs = retriever.invoke(query)

        if not docs:
            return "未在知识库中找到相关信息。"

        # 格式化输出结果
        result = "## 📚 知识库检索结果\n\n"
        for i, doc in enumerate(docs, 1):
            source = doc.metadata.get('source', '未知来源')
            source_name = os.path.basename(source)
            content = doc.page_content.strip()

            result += f"### 结果 {i}：{source_name}\n\n"
            result += f"{content}\n\n"
            result += "---\n\n"

        return result
    except Exception as e:
        return f"知识库检索失败：{str(e)}"


# RAG提示词模板，全局共享
rag_prompt = ChatPromptTemplate.from_template("""你是一个专业的知识问答助手。请根据提供的知识库内容，回答用户的问题。

知识库内容：
{context}

用户问题：
{question}

回答要求：
1. 必须基于知识库内容回答，不要编造信息
2. 如果知识库中没有相关信息，请明确说明"知识库中未找到相关信息"
3. 回答要简洁明了，逻辑清晰
4. 适当引用知识库中的原文内容

回答：""")


def build_rag_chain(retriever):
    """
    构建RAG链（延迟构建，仅在需要时创建）
    
    参数retriever会随vectorstore变化，所以需要动态构建
    rag_llm通过get_rag_llm()获取（延迟加载，首次调用时创建）
    rag_prompt是全局共享的
    """
    return (
        {"context": retriever, "question": RunnablePassthrough[Any]()}
        | rag_prompt
        | get_rag_llm()
        | StrOutputParser()
    )


@tool
def query_knowledge_base(query: str) -> str:
    """
    知识库问答 - RAG流程生成回答
    
    原理(RAG):
    1. 将用户问题转为向量，检索最相关的3个文档片段(context)
    2. 将context和question填入提示词模板
    3. 调用大模型生成基于知识库内容的准确回答
    
    优化点（延迟加载模式）：
    - rag_llm：通过get_rag_llm()延迟加载，首次调用时创建，后续复用缓存
    - rag_prompt：模块级别全局共享，避免重复构建
    - 仅retriever和rag_chain每次查询时创建（因为retriever依赖vectorstore）
    
    适用场景：需要直接获得答案的情况
    """
    global vectorstore

    if vectorstore is None:
        return "知识库为空，请先在 knowledge_base 目录下添加文档。"

    try:
        # 步骤1: 检索相关文档片段（每次查询都需要创建新的retriever）
        retriever = vectorstore.as_retriever(search_kwargs={"k": 3})

        # 步骤2: 构建RAG链（使用全局共享的rag_llm和rag_prompt）
        rag_chain = build_rag_chain(retriever)

        # 步骤3: 执行RAG链
        result = rag_chain.invoke(query)

        return f"## 🎯 知识库问答结果\n\n{result}"
    except Exception as e:
        return f"知识库问答失败：{str(e)}"
