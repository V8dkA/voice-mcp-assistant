# 讯飞星火 ASR 与 TTS 接口后端开发规范

本文档基于讯飞开放平台官方文档整理，用于本项目中**讯飞星火 ASR（语音识别）**与 **TTS（语音合成）** 两个接口的后端开发规范。开发时请以讯飞官方最新文档为准，本文档仅作项目内统一约定与速查。

---

## 一、通用说明

### 1.1 凭证获取

- 注册 [讯飞开放平台](https://www.xfyun.cn/) 并登录 [控制台](https://console.xfyun.cn/app/myapp)
- **ASR（实时语音转写大模型）**：在控制台开通「实时语音转写」服务，获取 `appId`、`accessKeyId`、`accessKeySecret`
- **TTS（在线语音合成）**：在控制台开通「语音合成」服务，获取 `appId`、`APIKey`、`APISecret`

注意：ASR 与 TTS 可能使用同一应用的不同服务，也可能使用不同应用，需在控制台确认各服务已开通且凭证对应正确。

### 1.2 环境与安全

- 请求均使用 **UTF-8** 编码
- 生产环境**强烈建议**使用 **wss / https**，避免明文传输
- 密钥（accessKeySecret、APISecret）仅保存在服务端环境变量或密钥管理服务中，不得写入前端或版本库

---

## 二、ASR（语音识别）接口规范

### 2.1 接口概述

- **产品名称**：实时语音转写大模型
- **官方文档**：<https://www.xfyun.cn/doc/spark/asr_llm/rtasr_llm.html>
- **协议**：WebSocket（推荐 wss）
- **请求地址**：`wss://office-api-ast-dx.iflyaisol.com/ast/communicate/v1?{请求参数}`

### 2.2 握手阶段：URL 请求参数

握手时，将所有参数以 `key1=value1&key2=value2` 形式拼接到 URL 的 query 中，**key 和 value 均需做 URL 编码（encode）**。

| 参数名 | 类型 | 必填 | 说明 |
|--------|------|------|------|
| appId | string | 是 | 讯飞开放平台应用 ID |
| accessKeyId | string | 是 | 应用 Key（控制台获取） |
| utc | string | 是 | 当前时间，格式：`2025-09-04T15:38:07+0800`（需 URL 编码） |
| signature | string | 是 | 按下方规则生成的签名字符串 |
| lang | string | 是 | 语种：`autodialect`（中英+方言）或 `autominor`（多语种，需单独开通） |
| audio_encode | string | 是 | 音频编码：`pcm_s16le` / `speex-7`、`speex-10` / `opus-wb`（推荐） |
| samplerate | long | 是 | 采样率，pcm 时必传：`16000` 或 `8000` |
| uuid | string | 否 | 业务侧用户/会话标识，防重放时建议传且每次不同 |
| role_type | short | 否 | 说话人分离：0 关闭（默认），2 开启实时角色分离 |
| feature_ids | string | 否 | 声纹 ID 列表，逗号分隔，需配合 role_type=2 |
| eng_punc | string | 否 | 标点：默认返回标点，`punc=0` 过滤标点 |
| pd | string | 否 | 领域个性化：如 court、finance、medical、tech 等 |

#### 2.2.1 signature 生成规则

1. **baseString**：除 `signature` 外，将所有请求参数按**参数名字母升序**排序，对键、值分别做 **URL 编码**，再按 `编码后键=编码后值&` 拼接，最后去掉末尾多余的 `&`。
   - 示例：`accessKeyId=XXX&appId=XXX&lang=cn&utc=2025-03-24T00%3A01%3A19%2B0800&uuid=xxx`
2. 使用 **accessKeySecret** 为密钥，对 baseString 做 **HmacSHA1**，得到二进制摘要。
3. 对摘要做 **Base64** 编码，得到最终 **signature**。

### 2.3 音频格式要求

| 项目 | 要求 |
|------|------|
| 采样率 | 16k（或 8k，需与 samplerate 一致） |
| 位长 | 16bit |
| 声道 | 单声道 |
| 格式 | pcm / speex / opus（与 audio_encode 一致） |
| 发送建议 | 每 40ms 发送约 1280 字节；发送间隔超 15 秒可能被服务端断开 |

### 2.4 实时通信阶段

- **上传音频**：通过 WebSocket 发送 **binary 帧**，内容为音频二进制数据（勿发 JSON 文本）。
- **结束标识**：音频发送完毕后，发送一条 **文本帧**，内容为 JSON：
  ```json
  {"end": true, "sessionId": "d49ddd6f-c451-35ea-b8c4-2c75af837caa"}
  ```
  sessionId 可由客户端生成，用于关联本次会话。

### 2.5 返回结果说明

- 服务端通过 WebSocket 下发的为 **JSON 文本**。
- **action**：`started` 握手成功，`result` 转写结果，`error` 异常。
- **转写正文**：从 `data.cn.st.rt` 中解析；最终结果以 `data.cn.st.rt[].ws[].cw[].w` 拼成句子；`data.ls === true` 表示当前句为最终结果。
- **错误码**：如 35001 鉴权失败、35002 用量不足、100002 签名错误等，详见官方「错误码表」。

### 2.6 后端实现要点

- 后端作为 WebSocket **客户端**连接讯飞 ASR 地址，并实现 signature 生成与 URL 拼接。
- 若前端上传音频流，后端需按 40ms/1280 字节左右转发给讯飞；或先收齐整段音频再按规范分片发送。
- 收到 `ls: true` 的 result 后，汇总当句文本；收到 `error` 或连接关闭时做错误处理与日志。

---

## 三、TTS（语音合成）接口规范

本项目优先采用 **在线语音合成 WebAPI 流式版**（v2），便于后端一次接收完整文本、流式或整段返回音频给前端。

### 3.1 接口概述（在线语音合成 v2）

- **官方文档**：<https://www.xfyun.cn/doc/tts/online_tts/API.html>
- **协议**：WebSocket（推荐 wss）
- **请求地址**：`wss://tts-api.xfyun.cn/v2/tts`
- **请求行**：`GET /v2/tts HTTP/1.1`

### 3.2 鉴权方式（握手 URL 参数）

鉴权参数通过 URL query 传递（需 URL 编码）：

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| host | string | 是 | 固定：`tts-api.xfyun.cn` |
| date | string | 是 | 当前时间，**GMT/UTC+0**，RFC1123 格式，如：`Thu, 01 Aug 2019 01:53:21 GMT` |
| authorization | string | 是 | 见下方生成规则 |

**authorization 生成步骤：**

1. **signature_origin** 字符串（换行符为 `\n`）：
   ```
   host: tts-api.xfyun.cn
   date: {date 的值，同上}
   GET /v2/tts HTTP/1.1
   ```
2. 使用 **APISecret** 对 signature_origin 做 **hmac-sha256**，得到摘要后再做 **Base64**，得到 `signature`。
3. **authorization_origin** 字符串：
   ```
   api_key="{APIKey}", algorithm="hmac-sha256", headers="host date request-line", signature="{上一步的 signature}"
   ```
   其中 `headers` 为固定字符串 `"host date request-line"`（不是实际 host/date 的值）。
4. 对 authorization_origin 做 **Base64**，得到最终 **authorization**，再放入 URL。

注意：服务端对 date 做时钟偏移校验，偏差超过约 300 秒会拒绝，请保证服务器时间或 NTP 同步正确。

### 3.3 业务参数（握手成功后通过 WebSocket 发送）

客户端发送 **一条 JSON 文本**（流式版可只发一次文本）：

| 层级 | 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|------|
| common | app_id | string | 是 | 讯飞应用 ID |
| business | aue | string | 是 | 音频编码：`raw`(pcm)、`lame`(mp3)、`opus`、`opus-wb`、`speex` 等 |
| business | vcn | string | 是 | 发音人，如 `xiaoyan`，需在控制台开通 |
| business | auf | string | 否 | 采样率：`audio/L16;rate=8000` 或 `audio/L16;rate=16000`，不传默认 16k |
| business | speed | int | 否 | 语速 0–100，默认 50 |
| business | volume | int | 否 | 音量 0–100，默认 50 |
| business | pitch | int | 否 | 音高 0–100，默认 50 |
| business | tte | string | 否 | 文本编码：UTF8、GB2312、GBK 等，建议 UTF8 |
| data | text | string | 是 | **Base64(文本)**，原文单次长度 &lt; 8000 字节（约 2000 汉字） |
| data | status | int | 是 | 固定为 2（流式版单次合成传 2） |

**示例：**

```json
{
  "common": { "app_id": "12345678" },
  "business": {
    "aue": "raw",
    "vcn": "xiaoyan",
    "speed": 50,
    "volume": 50,
    "pitch": 50,
    "tte": "UTF8"
  },
  "data": {
    "status": 2,
    "text": "5q2j5Zyo5Li65oKo5p+l6K+i5ZCI6..."
  }
}
```

发送结束后，可再发**结束标识**：`{"data":{"status":2}}`（无 text），然后等待服务端返回完毕并关闭连接。

### 3.4 返回结果说明

- 服务端通过 WebSocket 下发 **JSON 文本**。
- **code**：0 表示成功，非 0 见错误码。
- **data.audio**：Base64 编码的音频片段。
- **data.status**：1 合成中，2 合成结束。
- **data.ced**：当前已合成文本字节数（进度）。
- 可能有多帧；需在客户端按序拼接或播放 Base64 解码后的音频。若返回 **data 为空** 且 code 为 0，可忽略该帧。

### 3.5 音频与文本限制

| 项目 | 要求 |
|------|------|
| 单次文本长度 | Base64 前 &lt; 8000 字节（约 2000 汉字） |
| 音频格式 | pcm / mp3 / opus / speex 等（与 aue 一致） |
| 采样率 | 8k 或 16k（与 auf 一致） |

超长文本需按句或按段切分，多次请求；多次返回的 audio 可在后端或前端按顺序拼接/播放。

### 3.6 错误码（常见）

| 错误码 | 说明 | 处理建议 |
|--------|------|----------|
| 10005 | appid 授权失败 | 检查 app_id、是否开通 TTS 服务 |
| 10006/10007 | 参数缺失或无效 | 检查 common/business/data 必填项与取值 |
| 10109 | 文本长度非法 | 控制单次文本 &lt; 8000 字节 |
| 11200 | 无权限/未授权发音人/超量 | 控制台检查发音人与用量 |
| 10161 | Base64 解码失败 | 确认 data.text 为 Base64(UTF-8 文本) |

### 3.7 后端实现要点

- 后端作为 WebSocket **客户端**连接 `wss://tts-api.xfyun.cn/v2/tts`，使用 APIKey + APISecret 生成带 date、authorization 的握手 URL。
- 将「待合成文本」做 UTF-8 + Base64 后放入 `data.text`，与 common、business 一起组 JSON 发送。
- 循环接收帧，解码 `data.audio` 并拼接或流式返回给前端；当 `data.status === 2` 且无更多数据后关闭连接。
- 若前端需要整段播放，可将完整音频（如 pcm/mp3）一次性返回或写临时文件供前端拉取。

---

## 四、本项目中与前后端的衔接约定（建议）

- **ASR**：前端将麦克风录制的音频（建议 16k 16bit 单声道，或与后端约定格式）上传至后端；后端转成讯飞要求的格式并调用 ASR WebSocket，将识别得到的**最终文本**返回给前端或下一环节（意图识别）。
- **TTS**：后端在得到 Deepseek 生成的**回答文本**后，按 3.3 节组包调用 TTS，将得到的**音频流或整段音频**（如 Base64 或 URL）返回给前端播放。
- **统一错误**：建议将讯飞返回的 code/错误码映射为项目内统一错误码或文案，便于前端与日志排查。

---

## 五、参考链接

- 讯飞开放平台文档中心：<https://www.xfyun.cn/doc/>
- ASR 实时语音转写大模型：<https://www.xfyun.cn/doc/spark/asr_llm/rtasr_llm.html>
- TTS 在线语音合成 WebAPI：<https://www.xfyun.cn/doc/tts/online_tts/API.html>
- 错误码查询：<https://www.xfyun.cn/document/error-code>

---

*文档版本：v1.0 | 基于讯飞开放平台文档整理，具体以官方最新文档为准。*
