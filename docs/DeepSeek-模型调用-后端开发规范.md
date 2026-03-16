# DeepSeek 模型调用后端开发规范

本文档基于 DeepSeek API 官方文档整理，用于本项目中**调用 DeepSeek 大模型**进行意图识别与回答生成的后端开发规范。开发时请以 DeepSeek 官方最新文档为准，本文档仅作项目内统一约定与速查。

---

## 一、概述

### 1.1 接口兼容性

DeepSeek API **兼容 OpenAI API 格式**。在配置 `base_url` 和 `api_key` 后，可直接使用 OpenAI 官方 SDK 或任何兼容 OpenAI 的客户端访问 DeepSeek。

| 项目 | 说明 |
|------|------|
| **Base URL** | `https://api.deepseek.com`（也可使用 `https://api.deepseek.com/v1`，与模型版本无关） |
| **认证方式** | 请求头：`Authorization: Bearer <API_KEY>` |
| **API Key 获取** | [DeepSeek 开放平台 - API Keys](https://platform.deepseek.com/api_keys) |

### 1.2 核心端点

- **Chat Completions**：`POST https://api.deepseek.com/chat/completions`  
  用于对话补全，即给定消息列表，返回模型生成的回复。本项目中的「意图识别」与「根据 MCP 结果生成回答」均通过该接口完成。

### 1.3 模型选择

| 模型 ID | 说明 |
|---------|------|
| **deepseek-chat** | DeepSeek-V3.2 **非思考模式**，常规对话、意图识别、生成回答 |
| **deepseek-reasoner** | DeepSeek-V3.2 **思考模式**，先输出链式推理（reasoning_content）再输出最终答案（content） |

**本项目建议**：意图识别与生成回答可使用 `deepseek-chat`；若希望模型在调用工具前有更长的推理过程，可选用 `deepseek-reasoner` 或对 `deepseek-chat` 开启 `thinking` 参数。

---

## 二、认证

### 2.1 请求头

所有请求需携带：

```
Content-Type: application/json
Authorization: Bearer <DEEPSEEK_API_KEY>
```

### 2.2 安全约定

- API Key 仅保存在**服务端**（环境变量或密钥管理服务），不得写入前端或版本库。
- 建议使用环境变量名如 `DEEPSEEK_API_KEY`，在代码中通过 `process.env.DEEPSEEK_API_KEY` 或等价方式读取。

---

## 三、Chat Completions 请求规范

### 3.1 请求方式与 URL

- **方法**：POST  
- **URL**：`https://api.deepseek.com/chat/completions`  
- **Body**：JSON，见下表。

### 3.2 必填参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| **model** | string | 是 | 模型 ID：`deepseek-chat` 或 `deepseek-reasoner` |
| **messages** | array | 是 | 对话消息列表，至少 1 条。每条包含 `role` 与 `content`（或 tool 相关字段） |

### 3.3 messages 结构

每条消息为对象，包含：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| **role** | string | 是 | `system` / `user` / `assistant` / `tool` |
| **content** | string | 视角色而定 | 文本内容。assistant 可为 null（例如仅返回 tool_calls 时） |
| **name** | string | 否 | 参与者名称，用于区分同角色多人的场景 |
| **tool_call_id** | string | tool 消息必填 | 对应的 tool call 的 id |
| **reasoning_content** | string | 否 | 仅 deepseek-reasoner 或开启 thinking 时，上一轮 assistant 的推理内容，多轮时需按文档回传或清理 |

- **system**：系统提示，用于设定角色、意图识别规则、输出格式等。  
- **user**：用户输入，如 ASR 识别出的文本、或「根据以下 MCP 结果生成回答：…」。  
- **assistant**：模型历史回复；若上一轮有 **tool_calls**，需把 assistant 消息（含 `content`、`reasoning_content`、`tool_calls`）追加到 messages，再追加 **tool** 消息。  
- **tool**：工具执行结果，`role: "tool"`，`tool_call_id` 对应 assistant 的 `tool_calls[].id`，`content` 为工具返回的字符串（如 JSON 字符串）。

### 3.4 常用可选参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| **max_tokens** | integer | 见定价/文档 | 本次生成的最大 token 数，受模型上下文长度限制 |
| **temperature** | number | 1 | 采样温度，0～2。意图识别等建议偏小（如 0.2～0.3），回答生成可适当提高 |
| **top_p** | number | 1 | 核采样，0～1。与 temperature 二选一调节即可 |
| **stream** | boolean | false | 是否流式返回，true 时以 SSE 返回 data 序列，以 `data: [DONE]` 结束 |
| **stop** | string / array | - | 遇到该序列时停止生成，最多 16 个序列 |
| **frequency_penalty** | number | 0 | -2～2，降低重复 |
| **presence_penalty** | number | 0 | -2～2，鼓励新话题 |
| **response_format** | object | - | 固定输出格式，如 `{"type": "json_object"}` 保证输出为合法 JSON |
| **thinking** | object | - | 思考模式开关：`{"type": "enabled"}` 或 `{"type": "disabled"}`。使用 OpenAI SDK 时需放在 **extra_body** 中 |
| **tools** | array | - | 可供模型调用的函数/工具列表，见下文「工具调用」 |
| **tool_choice** | string / object | - | `none` / `auto` / `required` 或指定函数，控制是否必须调用工具 |

### 3.5 思考模式（deepseek-reasoner / thinking）

- **方式一**：直接使用模型 `deepseek-reasoner`。  
- **方式二**：使用 `deepseek-chat` 并在请求体中传 `"thinking": {"type": "enabled"}`（OpenAI SDK 下用 `extra_body={"thinking": {"type": "enabled"}}`）。

**输出**：

- **reasoning_content**：链式推理内容（与 `content` 同级）。  
- **content**：最终回答。  
- 多轮对话时，下一轮若为新问题，建议清除历史中的 `reasoning_content` 以节省带宽；若同一轮内有多轮 tool call，需把当轮的 `reasoning_content` 与 assistant、tool 消息一并回传，详见官方「Thinking Mode」文档。

**注意**：思考模式下，`temperature`、`top_p`、`presence_penalty`、`frequency_penalty` 设置不报错但**不生效**；`logprobs`、`top_logprobs` 会报错。思考模式最大输出长度默认 32K，最大 64K。

---

## 四、Chat Completions 响应规范

### 4.1 非流式响应（stream: false）

HTTP 200，Body 为 JSON，结构要点：

| 字段 | 说明 |
|------|------|
| **id** | 本次补全的唯一标识 |
| **choices** | 数组，通常仅 1 个元素 |
| **choices[0].message** | 模型生成的消息 |
| **choices[0].message.content** | 最终文本回复 |
| **choices[0].message.reasoning_content** | 思考模式下的推理内容（若有） |
| **choices[0].message.tool_calls** | 模型请求调用的工具列表（若有） |
| **choices[0].finish_reason** | 停止原因：`stop` / `length` / `content_filter` / `tool_calls` / `insufficient_system_resource` |
| **usage** | prompt_tokens、completion_tokens、total_tokens 等用量信息 |

**取回复文本**：`response.choices[0].message.content`。  
**取推理内容**：`response.choices[0].message.reasoning_content`。  
**取工具调用**：`response.choices[0].message.tool_calls`，再根据 `tool_calls[].function.name` 与 `tool_calls[].function.arguments` 执行对应 MCP 或本地工具，并将结果以 **tool** 消息形式追加到 messages 后再次调用 Chat Completions。

### 4.2 流式响应（stream: true）

- Content-Type 为 `text/event-stream`，每行 `data: <json>`，最后一行 `data: [DONE]`。  
- 每个 data 为「chat completion chunk」，包含 `choices[0].delta`（如 `delta.content`、`delta.reasoning_content`）。  
- 需在客户端按顺序拼接 `delta.content`（及可选 `delta.reasoning_content`）得到完整回复。  
- 若开启 `stream_options.include_usage`，在 `data: [DONE]` 前会多一块带 `usage` 的 chunk。

---

## 五、工具调用（Function Calling / Tool Calls）

用于让模型根据用户意图决定调用哪些工具（如高德 MCP），并传入参数。调用流程与 OpenAI 一致。

### 5.1 定义 tools

在请求体中传 **tools** 数组，每项结构示例：

```json
{
  "type": "function",
  "function": {
    "name": "get_weather",
    "description": "获取某地天气，需提供地点与日期。",
    "parameters": {
      "type": "object",
      "properties": {
        "location": { "type": "string", "description": "城市名，如杭州" },
        "date": { "type": "string", "description": "日期，YYYY-mm-dd" }
      },
      "required": ["location", "date"]
    }
  }
}
```

- **name**：函数名，建议与 MCP 工具名或业务逻辑一致，如 `maps_weather`。  
- **description**：供模型选择工具与填参用，需写清用途与参数含义。  
- **parameters**：JSON Schema，描述参数类型与必填项。最多支持 128 个函数。

### 5.2 模型返回 tool_calls

- **finish_reason** 为 `tool_calls` 时，**message.tool_calls** 非空。  
- 每项包含 **id**、**type**（一般为 `function`）、**function.name**、**function.arguments**（JSON 字符串）。  
- 后端根据 `name` 调用对应 MCP 或本地实现，将**字符串结果**（如 JSON 序列化）填入 **tool** 消息的 **content**，**tool_call_id** 填对应 **id**，追加到 messages，再次请求 Chat Completions；重复直到 **finish_reason** 为 `stop` 或 `length`，此时 **message.content** 即为最终回答。

### 5.3 tool_choice

- **none**：不调用任何工具（默认在未传 tools 时）。  
- **auto**：模型可自行决定是否调用工具（传了 tools 时的默认值）。  
- **required**：必须调用至少一个工具。  
- 也可指定具体函数：`{"type": "function", "function": {"name": "maps_weather"}}`。

### 5.4 strict 模式（Beta）

- 使用 `base_url: "https://api.deepseek.com/beta"`，且在 tools 的每个 function 上设置 **"strict": true**，模型会严格按 JSON Schema 输出参数。  
- 适用于对参数格式要求高的场景；Schema 需符合官方支持的类型（object、string、number、integer、boolean、array、enum、anyOf 等），详见官方「Function Calling」文档。

---

## 六、JSON 输出模式（意图识别等）

当需要模型输出**结构化 JSON**（如意图类型、实体、置信度）时：

1. 设置 **response_format**：`{"type": "json_object"}`。  
2. 在 **system** 或 **user** 中明确说明输出为 JSON，并给出示例格式。  
3. 合理设置 **max_tokens**，避免 JSON 被截断。  
4. 若遇空 content，可调整 prompt 或重试。

**注意**：未在 prompt 中说明要输出 JSON 时，仅设 `response_format` 可能导致模型一直输出空白直到达 max_tokens，因此 prompt 中必须包含「请以 JSON 格式输出」及示例。

---

## 七、错误码与限流

### 7.1 常见 HTTP 错误码

| 错误码 | 描述 | 处理建议 |
|--------|------|----------|
| **400** | 请求体格式错误 | 根据返回信息检查 JSON、必填字段、类型 |
| **401** | 认证失败 | 检查 API Key 是否正确、是否带 Bearer 前缀 |
| **402** | 余额不足 | 在平台充值 |
| **422** | 参数错误 | 根据错误信息调整参数（如 model、messages、tools 等） |
| **429** | 请求速率超限（RPM/TPM） | 降低并发或请求频率，必要时退避重试 |
| **500** | 服务器内部错误 | 稍后重试，持续则联系官方 |
| **503** | 服务繁忙 | 稍后重试 |

### 7.2 限流与超时

- 具体 RPM（每分钟请求数）、TPM（每分钟 token 数）以平台说明为准。  
- 请求在队列中等待时，可能长时间无响应；流式会发 keep-alive，非流式可能长时间挂起。若超过约 10 分钟未开始处理，连接可能被关闭，需做好超时与重试策略。

---

## 八、在本项目中的使用建议

### 8.1 意图识别（第一次调用 DeepSeek）

- **输入**：ASR 识别出的用户文本。  
- **方式**：  
  - 若需结构化结果：system 中说明「根据用户语句识别意图与实体，输出 JSON」，并设 `response_format: { type: "json_object" }`，再解析返回的 `content` 得到意图与参数（如地点、城市等）。  
  - 若仅需自然语言理解：可直接用 user 消息 + 简单 system，再根据 `content` 或后续 tool_calls 判断意图。  
- **模型**：`deepseek-chat` 即可；temperature 建议 0.2～0.3，减少随机性。

### 8.2 根据 MCP 结果生成回答（第二次调用 DeepSeek）

- **输入**：user 消息中附带高德 MCP 返回的文本或摘要（如 POI 列表、路线、天气等）。  
- **system**：可约定「你是一个出行助手，根据以下数据用简短、口语化的句子回答用户」。  
- **输出**：取 `message.content` 作为 TTS 的输入文本。  
- **模型**：`deepseek-chat`；temperature 可略高（如 0.5～0.7）使表达更自然。

### 8.3 与高德 MCP 的配合

- **方式 A**：后端先调 DeepSeek 做意图识别（可返回 JSON 或自然语言），再根据意图调用高德 MCP 对应工具，取得结果后再调 DeepSeek 生成回答。  
- **方式 B**：将高德 MCP 工具以 **tools** 形式传给 DeepSeek，由模型直接返回 **tool_calls**，后端执行 MCP 调用并把结果以 **tool** 消息回传，由 DeepSeek 一次或多次调用后生成最终 **content**，再交给 TTS。  

两种方式在规范上均符合上述请求/响应与工具调用约定，可按架构选择其一或组合使用。

---

## 九、参考链接

- DeepSeek API 文档（英文）：<https://api-docs.deepseek.com/>
- 首次调用示例：<https://api-docs.deepseek.com/>
- Chat Completion 接口：<https://api-docs.deepseek.com/api/create-chat-completion>
- 思考模式：<https://api-docs.deepseek.com/guides/thinking_mode>
- 工具调用：<https://api-docs.deepseek.com/guides/tool_calls>、<https://api-docs.deepseek.com/guides/function_calling>
- JSON 输出：<https://api-docs.deepseek.com/guides/json_mode>
- 错误码（中文）：<https://api-docs.deepseek.com/zh-cn/quick_start/error_codes>
- API Key 管理：<https://platform.deepseek.com/api_keys>

---

*文档版本：v1.0 | 基于 DeepSeek API 官方文档整理，具体以官方最新文档为准。*
