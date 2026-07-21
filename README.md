# 🤖 多功能智能助手

集成食谱推荐、缺陷检测、知识检索三大核心功能的智能助手项目，基于 FastAPI + LangChain + LangGraph 构建。

## 版本说明
- **MyAgent1.0**: 只有食谱推荐和缺陷检测，输出标签有问题以及输出不全/无法输出图片
- **MyAgent2.0**: 解决缺陷标签不正确、输出不全、无法输出图片等问题
- **MyAgent3.0**: 解决缺陷检测会话记忆冗余，消耗巨量token、查看历史信息清空消息新建会话只能对当前单次会话操作等问题
- **MyAgent4.0**: 新增本地知识检索功能，利用RAG知识检索增强，不过是封装为tool，而不是单独的子Agent

## ✨ 功能特性

| 功能 | 描述 | 使用方式 |
|------|------|----------|
| 🍳 **食谱推荐** | 上传食材图片，自动识别食材并推荐烹饪食谱 | 上传食材图片 |
| 🔍 **缺陷检测** | 上传产品图片，使用 YOLO 模型检测缺陷位置和类型 | 上传产品图片 + 输入"检测"等关键词 |
| 📚 **知识检索** | 基于公司内部知识库的智能问答系统（RAG） | 直接输入公司相关问题 |

## 🛠️ 技术栈

### 后端
- **框架**: FastAPI + Uvicorn
- **LLM框架**: LangChain + LangGraph
- **向量数据库**: ChromaDB
- **模型服务**: 阿里达摩院 DashScope
- **计算机视觉**: OpenCV + YOLO11 ONNX
- **数据库**: SQLite (会话管理)
- **云存储**: 阿里云 OSS

### 前端
- **界面**: HTML5 + CSS3 + JavaScript
- **风格**: 毛玻璃效果 + 响应式设计
- **交互**: 流式消息响应 + 多会话管理

## 📁 目录结构

```
MyAgent/
├── app/                          # 核心应用目录
│   ├── agents/                   # Agent 逻辑
│   │   └── personal_chief.py     # 主 Agent（工具调用、状态管理）
│   ├── api/                      # API 路由
│   │   └── v1/
│   │       ├── chat.py           # 对话接口（流式/历史/会话管理）
│   │       └── oss.py            # OSS 上传签名
│   ├── common/                   # 公共模块
│   │   └── logger.py             # 日志配置
│   ├── models/                   # 数据模型
│   │   └── schemas.py            # Pydantic 模式定义
│   ├── static/                   # 前端静态资源
│   │   ├── index.html            # 主页面
│   │   ├── css/style.css         # 样式文件
│   │   └── js/chat.js            # 交互逻辑
│   ├── tools/                    # 工具模块
│   │   ├── defect_detection.py   # 缺陷检测工具
│   │   └── knowledge_retrieval.py# 知识检索工具（RAG）
│   ├── temp/                     # 临时文件
│   ├── main.py                   # 应用入口
│   └── app.log                   # 应用日志
├── db/                           # 数据库目录
│   ├── chroma/                   # Chroma 向量库
│   └── personal_chief.db         # LangGraph 会话存储
├── knowledge_base/               # 知识库文档
│   ├── company_policy.txt        # 公司政策文档
│   └── product_info.txt          # 产品信息文档
├── yolo11onnx/                   # YOLO 模型目录
│   └── best.onnx                 # 缺陷检测模型
├── .env                          # 环境变量配置
├── pyproject.toml                # 项目依赖配置
└── uv.lock                       # 依赖锁文件
```

## 🚀 快速开始

### 环境要求

- **Python**: >= 3.14
- **包管理器**: uv (推荐)
- **API Key**: 需配置阿里云 DashScope、Tavily 搜索等服务

### 1. 克隆项目

```bash
git clone <your-repo-url>
cd MyAgent
```

### 2. 创建虚拟环境

```bash
# 使用 uv 创建虚拟环境
uv venv

# 激活虚拟环境
# Windows PowerShell
.venv\Scripts\Activate.ps1

# Linux/Mac
source .venv/bin/activate
```

### 3. 安装依赖

```bash
# 使用 uv 安装所有依赖
uv pip install -e .
```

### 4. 配置环境变量

复制 `.env` 文件并填写 API Key：

```bash
# 复制配置文件模板
cp .env.example .env  # 如果没有 .env.example，直接编辑 .env
```

编辑 `.env` 文件，填入以下配置：

```env
# 阿里达摩院 API Key（必填）
DASHSCOPE_API_KEY=your-dashscope-api-key
DASHSCOPE_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1

# Tavily 搜索 API Key（可选）
TAVILY_API_KEY=your-tavily-api-key

# 阿里云 OSS 配置（图片上传用，可选）
OSS_ACCESS_KEY_ID=your-oss-access-key-id
OSS_ACCESS_KEY_SECRET=your-oss-access-key-secret
OSS_BUCKET=your-oss-bucket-name

# LangSmith 配置（可选，用于调试）
LANGSMITH_API_KEY=your-langsmith-key
LANGSMITH_TRACING=false
```

### 5. 准备知识库（可选）

将公司内部文档放入 `knowledge_base/` 目录，支持 `.txt` 格式：

```bash
knowledge_base/
├── company_policy.txt    # 公司政策
└── product_info.txt      # 产品信息
```

首次启动时，系统会自动将文档加载到向量库。

### 6. 启动服务

```bash
# 开发模式（自动重载）
uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload

# 或使用 python 命令
python -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
```

### 7. 访问界面

打开浏览器访问：

```
http://127.0.0.1:8001
```

## 📖 使用指南

### 功能使用

#### 1. 食谱推荐
1. 点击图片上传按钮 📷
2. 选择食材图片
3. 点击发送按钮 ➤
4. 等待助手识别食材并推荐食谱

#### 2. 缺陷检测
1. 点击图片上传按钮 📷
2. 选择产品图片
3. 输入包含"检测"、"缺陷"等关键词的消息
4. 点击发送按钮 ➤
5. 查看检测报告（包含缺陷位置和类型）

#### 3. 知识检索
1. 在输入框中输入公司相关问题
2. 点击发送按钮 ➤
3. 助手会从知识库中检索相关内容并生成回答

### 会话管理

- **新建会话**: 点击"新建会话"按钮，创建独立的对话线程
- **查看历史**: 点击"历史"按钮，查看所有历史会话
- **清空会话**: 点击"清空"按钮，清空当前会话的消息
- **切换会话**: 在历史列表中点击"查看"按钮切换会话

## 🏗️ 项目架构

### Agent 架构

```
用户输入 → FastAPI → LangGraph Agent → 工具调用 → 返回结果
                    ↓
            状态管理(SQLite)
                    ↓
            工具选择(LLM决策)
                    ↓
            ┌──────┴──────┬────────┐
            ▼             ▼        ▼
        web_search  defect_detection  knowledge_retrieval
```

### RAG 流程（知识检索）

```
文档加载 → 文本分割 → 向量嵌入 → 向量存储(Chroma)
                                    ↓
用户查询 → 向量检索 → 构建上下文 → LLM生成回答
```

### 缺陷检测流程

```
图片上传 → OSS存储 → URL传递 → YOLO推理 → NMS过滤 → 结果绘制 → 报告生成
```

## 🔧 配置说明

### 关键配置项

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `DASHSCOPE_API_KEY` | 阿里达摩院 API Key | 必填 |
| `TAVILY_API_KEY` | Tavily 搜索 API Key | 可选 |
| `OSS_ACCESS_KEY_ID` | OSS 访问密钥 ID | 可选 |
| `OSS_ACCESS_KEY_SECRET` | OSS 访问密钥 | 可选 |
| `OSS_BUCKET` | OSS Bucket 名称 | 可选 |

### 端口配置

默认端口为 `8001`，可在 `app/main.py` 中修改：

```python
uvicorn.run("app.main:app", host="127.0.0.1", port=8001, reload=True)
```

## 🐛 常见问题

### Q1: 服务启动失败，提示模块找不到
```bash
# 确保已激活虚拟环境
.venv\Scripts\Activate.ps1

# 重新安装依赖
uv pip install -e .
```

### Q2: 知识检索返回空结果
```bash
# 检查知识库目录是否有文档
ls knowledge_base/

# 删除旧的向量库，重新生成
rm -rf db/chroma/

# 重启服务
uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
```

### Q3: 图片上传失败
```bash
# 检查 OSS 配置是否正确
# 确保 Bucket 权限设置正确
# 检查网络连接
```

### Q4: 向量库加载警告
```
LangChainDeprecationWarning: The class `Chroma` was deprecated...
```
这是 LangChain 版本警告，不影响功能。如需消除警告，安装新版本：
```bash
uv pip install langchain-chroma
```

## 📝 开发说明

### 添加新工具

1. 在 `app/tools/` 目录下创建新工具文件
2. 使用 `@tool` 装饰器定义工具函数
3. 在 `app/agents/personal_chief.py` 中注册工具：

```python
tools=[web_search, defect_detection, search_knowledge_base, query_knowledge_base, your_new_tool]
```

### 修改系统提示词

编辑 `app/agents/personal_chief.py` 中的 `system_prompt` 变量，添加工具使用说明。

## 📄 许可证

MIT License

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

---

**Made with ❤️**
