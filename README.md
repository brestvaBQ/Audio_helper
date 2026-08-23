# 语音约碰面地点助手

说一句话，帮你和朋友找中间的碰面地点。

对着网页按住说话，例如：「我在杭州东站，朋友在蒋村地铁站，在哪碰面合适？」——系统会识别语音、提取两个地址和碰面意图，在高德地图上计算中间位置、搜索附近真实店铺，最后用语音播报推荐结果。

## 链路示意图

```mermaid
sequenceDiagram
    participant U as 用户
    participant FE as 前端 (5175)
    participant BE as 后端 (8003)
    participant ASR as 百炼 ASR
    participant LLM as DeepSeek
    participant MAP as 高德 Web 服务
    participant TTS as 百炼 TTS

    U->>FE: 按住说话（webm）
    FE->>BE: POST /upload
    BE-->>FE: 保存成功

    FE->>BE: POST /asr
    BE->>ASR: qwen3-asr-flash
    ASR-->>BE: 识别文字
    BE-->>FE: text

    FE->>BE: POST /extract
    BE->>LLM: deepseek-v4-flash
    LLM-->>BE: address_a / address_b / category
    BE-->>FE: 三个槽位

    FE->>BE: POST /search
    BE->>MAP: 地理编码 ×2
    BE->>BE: 计算中点
    BE->>MAP: 周边 POI 搜索
    BE-->>FE: 中点 + Top 3 地点

    FE->>BE: POST /finalize
    BE->>LLM: 生成播报语
    BE->>TTS: qwen3-tts-flash (Cherry)
    TTS-->>BE: 音频
    BE-->>FE: reply_text + audio_base64

    FE->>U: 展示结果 + 自动播报
```

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | React、Vite、Axios、MediaRecorder API |
| 后端 | Python、FastAPI、Uvicorn、httpx、aiofiles、python-dotenv |
| 语音识别 (ASR) | 阿里百炼 `qwen3-asr-flash` |
| 信息提取 / 播报整理 | DeepSeek `deepseek-v4-flash` |
| 地图服务 | 高德 Web 服务 API（地理编码 + 周边搜索） |
| 语音合成 (TTS) | 阿里百炼 `qwen3-tts-flash`（音色 Cherry） |

## 本地运行

### 1. 克隆仓库

```bash
git clone git@github.com:brestvaBQ/Audio_helper.git
cd Audio_helper
```

### 2. 配置环境变量

```bash
cd backend
cp .env.example .env
# 编辑 .env，填入各服务的 API Key（见下方说明）
```

### 3. 启动后端（端口 8003）

**Windows PowerShell**

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload --port 8003
```

**macOS / Linux**

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8003
```

验证：浏览器打开 http://localhost:8003/health ，应返回 `{"status":"ok"}`。

### 4. 启动前端（端口 5175）

新开一个终端：

```bash
cd frontend
npm install
npm run dev
```

浏览器打开 http://localhost:5175/ ，按住录音按钮说话即可体验完整流程。

## 环境变量（`backend/.env`）

> 只配置变量名，真实 Key 请自行申请，**不要提交到 Git**。

| 变量名 | 说明 | 占位符示例 |
|--------|------|------------|
| `PORT` | 后端监听端口 | `8003` |
| `CORS_ORIGINS` | 允许跨域的前端地址 | `http://localhost:5175` |
| `BAILIAN_API_KEY` | 阿里百炼 API Key（ASR + TTS） | `sk-xxxxxxxx` |
| `DASHSCOPE_API_KEY` | 百炼备用 Key（预留） | `sk-xxxxxxxx` |
| `DEEPSEEK_API_KEY` | DeepSeek API Key | `sk-xxxxxxxx` |
| `DEEPSEEK_BASE_URL` | DeepSeek 接口地址 | `https://api.deepseek.com` |
| `AMAP_API_KEY` | 高德 Web 服务 API Key | `xxxxxxxxxxxxxxxx` |

## 已知限制

- **录音格式**：浏览器录制 webm，部分环境下 ASR 识别效果受麦克风质量影响。
- **中点算法**：当前为经纬度算术平均，非球面大圆中点，远距离时略有偏差。
- **POI 搜索**：固定 3 km 半径、返回 Top 3；category 为自然语言关键词，依赖高德匹配精度。
- **自动播放**：浏览器可能拦截无用户手势的自动播放，需手动点「播放语音回复」。
- **密钥与配额**：ASR、TTS、DeepSeek、高德均受各平台 QPS 与计费限制，生产环境需额外做限流与监控。
- **仅本地开发**：前后端地址写死为 `localhost`，未做生产部署配置。

## 下一步计划

- [ ] 合并为单一 `/meet` 接口，减少前端多次往返
- [ ] 中点改用球面算法，提升远距离精度
- [ ] 支持地图可视化，标注两人位置、中点与推荐 POI
- [ ] 生产环境部署（HTTPS、环境变量、CORS 白名单）
- [ ] 增加单元测试与接口集成测试
- [ ] 失败路径统一 TTS 语音提示（当前仅成功路径播报）

## 项目结构

```
audio_project/
├── backend/          # FastAPI 后端
│   ├── main.py       # 路由入口
│   ├── config.py     # 读取 .env
│   ├── services/     # ASR、提取、地图、播报等业务逻辑
│   └── storage/      # 上传音频落盘（gitignore）
├── frontend/         # Vite + React 前端
│   └── src/
│       ├── api/      # Axios 请求封装
│       └── hooks/    # 录音 Hook
└── README.md
```

## License

MIT（如需调整请自行修改）
