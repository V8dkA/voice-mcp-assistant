# 高德地图 MCP 工具开发规范

本文档基于高德开放平台 MCP Server 官方文档整理，用于本项目中**高德地图 MCP 工具**的接入与调用规范。开发时请以高德官方最新文档为准，本文档仅作项目内统一约定与速查。

---

## 一、概述

### 1.1 产品说明

高德地图 MCP Server 基于 **Model Context Protocol（MCP）** 协议，将高德开放平台的位置服务、POI 检索、路径规划、天气等能力封装为标准化工具，供大模型或后端通过 MCP 协议调用，无需直接对接高德 Web 服务 API 的细节。

- **官方文档**：<https://lbs.amap.com/api/mcp-server>
- **能力概览**：位置服务、地点搜索、路径规划、天气查询、导航唤端、打车、生成专属地图等。

### 1.2 接入方式

高德 MCP Server 支持多种接入方式，**后端调用时**可根据运行环境选择：

| 方式 | 说明 | 适用场景 |
|------|------|----------|
| **Streamable HTTP** | 通过 URL 直接连接，推荐 | Cursor、Claude 及各类支持 MCP 的客户端；后端 HTTP 客户端 |
| **SSE** | Server-Sent Events 长连接 | 需要服务端推送、与大模型平台（如 Spring AI）集成 |
| **Node.js I/O** | 通过 npx 启动本地 MCP 服务进程 | 本地开发、Node 环境 |

**配置 URL 格式：**

- Streamable HTTP：`https://mcp.amap.com/mcp?key=您的高德Key`
- SSE：`https://mcp.amap.com/sse?key=您的高德Key`

Key 需在高德开放平台创建应用并添加 **Web 服务** 类型的 Key，详见下文「创建应用和 Key」。

---

## 二、创建应用和 Key

### 2.1 步骤概要

1. **注册/登录**：[高德开放平台控制台](https://console.amap.com/)，无账号则[注册开发者](https://console.amap.com/dev/id)。
2. **创建应用**：进入【应用管理】→【创建新应用】，填写应用名称等信息。
3. **添加 Key**：在对应应用下点击【添加 Key】，**服务平台选择「Web 服务」**。
4. **获取 Key**：创建成功后获得 Key 及安全密钥，请妥善保管，仅用于服务端或受控环境。

### 2.2 使用与安全

- Key 作为 URL 参数传递（如 `?key=xxx`），仅限在**服务端或受信任环境**使用，避免暴露在前端页面或公开仓库。
- 本项目若由后端统一调用高德 MCP，建议将 Key 放在环境变量或密钥管理服务中，由后端拼接到 MCP 请求 URL。

---

## 三、MCP 工具能力与参数规范

以下工具名称与参数基于官方能力介绍及社区实践整理。**实际工具名以 MCP Server 的 `list_tools` 返回为准**，接入时建议先列出工具列表再做绑定。

### 3.1 位置与地理

#### maps_geo（地理编码）

将结构化地址转换为高德经纬度坐标。

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| address | string | 是 | 地址文本，如「北京市朝阳区阜通东大街6号」 |
| city | string | 否 | 城市名称，可提高解析准确率 |

**输出**：location（经纬度，如 `"116.480881,39.989410"`）。

---

#### maps_regeocode（逆地理编码）

将高德经纬度坐标转换为行政区划及周边地址信息。

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| location | string | 是 | 经纬度，格式为 `经度,纬度`，如 `116.480881,39.989410` |

**输出**：addressComponent（省、市、区、街道等结构化地址信息）。

---

#### maps_ip_location（IP 定位）

根据 IP 地址解析所在位置。

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| ip | string | 是 | IP 地址 |

**输出**：province、city、adcode 等。

---

### 3.2 天气

#### maps_weather（天气查询）

根据城市名称或 adcode 查询天气预报。

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| city | string | 是 | 城市名称（如「北京」）或城市 adcode |

**输出**：forecasts（预报天气信息）。

**调用示例（Spring AI）**：

```java
mcpClient.callTool(new McpSchema.CallToolRequest("maps_weather", Map.of("city", "北京")));
```

---

### 3.3 POI 搜索

#### maps_text_search（关键词搜索）

按关键词搜索 POI 地点。

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| keywords | string | 是 | 搜索关键词 |
| city | string | 否 | 限定城市，提高相关性 |

**输出**：suggestion（搜索建议）、pois（地点列表）。

---

#### maps_around_search（周边搜索）

按中心点坐标与半径搜索周边 POI。

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| keywords | string | 是 | 搜索关键词 |
| location | string | 是 | 中心点经纬度，格式 `经度,纬度` |
| radius | number/string | 否 | 搜索半径（单位：米） |

**输出**：pois（地点列表）。

---

#### maps_search_detail（详情搜索）

根据 POI ID 查询地点详情（ID 来自关键词搜或周边搜结果）。

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| id | string | 是 | 关键词搜或周边搜返回的 poi id |

**输出**：location、address、business_area、city、type 等详细字段。

---

### 3.4 路径规划与距离

#### maps_direction_driving（驾车路径规划）

根据起终点经纬度规划驾车路线。

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| origin | string | 是 | 起点经纬度，`经度,纬度` |
| destination | string | 是 | 终点经纬度，`经度,纬度` |

**输出**：origin、destination、paths（路线详情）等。

---

#### maps_direction_walking（步行路径规划）

规划步行路线，支持 100km 以内。

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| origin | string | 是 | 起点经纬度 |
| destination | string | 是 | 终点经纬度 |

**输出**：origin、destination、paths。

---

#### maps_bicycling（骑行路径规划）

规划骑行路线，考虑天桥、单行线、封路等，最大支持约 500km。

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| origin | string | 是 | 起点经纬度 |
| destination | string | 是 | 终点经纬度 |

**输出**：distance、duration、steps 等。

---

#### maps_direction_transit_integrated（公交路径规划）

综合公交/地铁/火车等公共交通的路线规划；**跨城时必须传起点、终点城市**。

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| origin | string | 是 | 起点经纬度 |
| destination | string | 是 | 终点经纬度 |
| city | string | 跨城必填 | 起点城市 |
| cityd | string | 跨城必填 | 终点城市 |

**输出**：origin、destination、distance、transits（方案列表）等。

---

#### maps_distance（距离测量）

测量两点间距离，支持驾车、步行或球面距离等。

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| origin | string | 是 | 起点经纬度 |
| destination | string | 是 | 终点经纬度 |

**输出**：origin_id、dest_id、distance、duration 等。

---

### 3.5 导航、打车与专属地图（2025 年 5 月升级能力）

#### 导航到目的地

根据目的地经纬度生成高德导航唤端链接，用户可在高德地图 APP 中打开导航。

- **输入**：目的地经纬度（具体参数名以 list_tools 为准，可能为 `location` 或 `destination`）。
- **输出**：高德导航唤端链接。

#### 打车

根据起终点经纬度生成打车唤端链接。

- **输入**：origin（起点经纬度）、destination（终点经纬度）。
- **输出**：高德打车唤端链接。

#### 生成专属地图

将行程名称与行程详情（每日描述、途径点位等）导入高德，生成专属地图唤端链接。

- **输入**：行程名称、行程详情（每日行程描述、途径点位等）。
- **输出**：专属地图唤端链接。

上述三个能力的 **MCP 工具名称** 以高德 MCP Server 当前版本为准，接入时请通过 `list_tools` 或[更新日志](https://lbs.amap.com/api/mcp-server/changelog)确认。

---

## 四、在本项目中的使用方式

### 4.1 架构中的位置

- 用户语音 → ASR → 文本 → **Deepseek 意图识别** → 若涉及地点、路线、天气等，则**由后端调用高德 MCP 工具** → 将 MCP 返回结果再交给 **Deepseek 生成回答** → TTS → 前端播放。

### 4.2 后端调用高德 MCP 的两种常见方式

1. **HTTP 请求高德 MCP 端点（Streamable HTTP）**  
   后端作为 MCP 客户端，向 `https://mcp.amap.com/mcp?key=xxx` 发起 MCP 协议规定的请求（如 list_tools、call_tool），解析 JSON 结果并抽取业务所需字段（如 pois、paths、forecasts）。

2. **通过 MCP SDK 连接**  
   若使用支持 MCP 的 SDK（如 Spring AI 的 `McpAsyncClient`、Node 的 MCP 客户端），可配置高德 SSE 地址 `https://mcp.amap.com/sse?key=xxx`，通过 SDK 的 `callTool(toolName, arguments)` 调用上述工具，再将返回内容交给 Deepseek 生成自然语言回答。

### 4.3 参数与坐标格式约定

- **经纬度**：统一使用高德坐标系，格式为字符串 `"经度,纬度"`，例如 `"116.480881,39.989410"`。  
- **城市**：中文城市名或 adcode 均可，与官方文档保持一致。  
- **radius**：周边搜索半径单位为米。  
- 若用户说的是「北京天安门」「朝阳区某某大厦」等，可先调用 **maps_geo** 得到经纬度，再调用路径规划或 **maps_around_search**。

### 4.4 错误与限流

- 高德 MCP 依赖高德开放平台 Key，需关注控制台中该 Key 的**配额、QPS、日调用量**限制。  
- 返回结果中若有错误码或错误信息，建议在后端统一捕获并映射为业务错误码或提示文案，便于前端与 Deepseek 生成友好回复。

---

## 五、快速接入参考（Cursor / 本地）

在 Cursor 等支持 MCP 的客户端中，可在设置里添加高德 MCP Server，便于调试或让 AI 直接使用地图能力：

**Streamable HTTP（推荐）：**

```json
{
  "mcpServers": {
    "amap-maps-streamableHTTP": {
      "url": "https://mcp.amap.com/mcp?key=您在高德官网上申请的key"
    }
  }
}
```

**SSE：**

```json
{
  "mcpServers": {
    "amap-amap-sse": {
      "url": "https://mcp.amap.com/sse?key=您在高德官网上申请的key"
    }
  }
}
```

**Node.js I/O（需 Node v22.14.0+）：**

```json
{
  "mcpServers": {
    "amap-maps": {
      "command": "npx",
      "args": ["-y", "@amap/amap-maps-mcp-server"],
      "env": {
        "AMAP_MAPS_API_KEY": "您在高德官网上申请的key"
      }
    }
  }
}
```

---

## 六、参考链接

- 高德 MCP Server 概述：<https://lbs.amap.com/api/mcp-server>
- 高德 MCP Server 概述（能力详情）：<https://lbs.amap.com/api/mcp-server/summary>
- 创建应用和 Key：<https://lbs.amap.com/api/mcp-server/create-project-and-key>
- 快速接入：<https://lbs.amap.com/api/mcp-server/gettingstarted>
- 更新日志：<https://lbs.amap.com/api/mcp-server/changelog>
- 高德开放平台控制台：<https://console.amap.com/>

---

*文档版本：v1.0 | 基于高德开放平台 MCP Server 文档整理，具体以官方最新文档为准。*
