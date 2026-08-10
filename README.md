# wechat-ui — 纯视觉消息网关（零侵入）

子服插件：找窗 → 截图 → **像素差分** → OCR → 键鼠发文本。HTTP/WS 供主服 Tasker。

**明确拒绝**：DLL / WeChatFerry / spy Hook / 读聊天库 / 脚本注入进程。

## 开源参考（学思路，不 vendor 抄库）

| 项目 | 要点 |
|------|------|
| [autovx](https://github.com/9zhaoez/autovx) | 截图 + OCR + 像素差分，有变化才识别 |
| [UseChat](https://github.com/CosmosShadow/usechat) | Computer Use：窗口/OCR/键鼠，不破解协议 |
| [sightflow-agent](https://github.com/deepdadou/sightflow-agent) | 视觉驱动 IM，无 API/无注入 |
| [chat-vision-demo](https://github.com/xuyuanquant/chat-vision-demo) | 边界声明：No hook / No injection |

本仓 MVP 对齐上述「纯屏幕 RPA」边界；不引入 UIA 深树（微信 4.x 常为空）、不引 VLM（可后续加）。

## 安装

```powershell
cd subserver/pyserver
uv sync
uv run xrk-deps
# 可见窗口（任选其一）
powershell -ExecutionPolicy Bypass -File apis/wechat-ui/scripts/start-visible.ps1
# 或双击 apis/wechat-ui/scripts/start-visible.bat
```

1. 登录 PC 微信，窗口保持可见  
2. `POST http://127.0.0.1:8000/api/wechat-ui/reconnect` → `backend=vision`  
3. 默认监控「文件传输助手」

若曾装过 `wcferry`，请勿再装；`.venv` 里残留目录可删：`Remove-Item -Recurse .venv\Lib\site-packages\wcferry`。

## API

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/wechat-ui/send` | 发文本 |
| POST | `/api/wechat-ui/monitor` | 监控会话 |
| POST | `/api/wechat-ui/reconnect` | 重绑窗口 |
| GET | `/api/wechat-ui/status` | 状态 |
| WS | `/api/wechat-ui/ws` | 收消息 |

配置：`data/wechat-ui/config.yaml`（模板 `default_config.yaml`）。布局偏差调 `vision.chat_roi`。

## 局限

仅文本；OCR 会漏/误识；发送短暂抢前台；像素无变化则跳过 OCR。
