/**
 * 微信 UI 网关 Tasker（子服 wechat-ui）
 * WS 收消息 → wechatui.message；发送走 AgentRuntime.callSubserver
 */
import WebSocket from 'ws'
import { TaskerBase } from '#infrastructure/tasker/tasker-base.js'
import { getSubserverConfig } from '#utils/subserver-client.js'
import CommonConfigRegistry from '#infrastructure/commonconfig/loader.js'
import RuntimeUtil from '#utils/runtime-util.js'

const LOG_TAG = 'WechatUiTasker'
const TASKER = 'wechatui'
const RECONNECT_MS = 5000

AgentRuntime.tasker.push(
  new (class WechatUiTasker {
    id = 'WeChat'
    name = 'WechatUi'
    path = this.name
    botId = 'wechat-ui'
    ws = null
    reconnectTimer = null
    stopping = false

    async load() {
      const cfg = await this.readConfig()
      if (cfg.enabled === false) {
        RuntimeUtil.makeLog('info', 'wechat-ui 已禁用，跳过连接', LOG_TAG)
        return
      }
      this.botId = String(cfg.self_id || 'wechat-ui')
      this.initBot(cfg)
      this.connectWs()
    }

    async readConfig() {
      try {
        const entry = CommonConfigRegistry.get('wechat-ui')
        if (entry?.read) {
          const data = await entry.read()
          return data && typeof data === 'object' ? data : {}
        }
      } catch (err) {
        RuntimeUtil.makeLog('warn', `读取 wechat-ui 配置失败: ${err.message}`, LOG_TAG)
      }
      return {}
    }

    initBot(cfg = {}) {
      if (!AgentRuntime.uin.includes(this.botId)) AgentRuntime.uin.push(this.botId)

      const botInstance = TaskerBase.createBotInstance(
        {
          id: this.botId,
          name: cfg.nickname || 'WeChat UI',
          type: TASKER,
          info: { nickname: cfg.nickname || 'WeChat UI' },
          tasker: this
        },
        AgentRuntime
      )

      botInstance.sendMsg = async (msg, peer = {}) => this.sendMsg(msg, peer)
      botInstance.reply = botInstance.sendMsg
      botInstance.pickFriend = (user_id) => ({
        user_id,
        nickname: user_id,
        sendMsg: async (msg) => this.sendMsg(msg, { user_id, message_type: 'private' })
      })
      botInstance.pickGroup = (group_id) => ({
        group_id,
        group_name: group_id,
        sendMsg: async (msg) => this.sendMsg(msg, { group_id, message_type: 'group' })
      })
      botInstance._ready = true

      AgentRuntime[this.botId] = botInstance
      AgentRuntime.wechatui = botInstance
    }

    resolveWsUrl() {
      const { host, port } = getSubserverConfig('pyserver')
      return `ws://${host}:${port}/api/wechat-ui/ws`
    }

    connectWs() {
      if (this.stopping) return
      const url = this.resolveWsUrl()
      RuntimeUtil.makeLog('info', `连接 wechat-ui WS: ${url}`, LOG_TAG)

      try {
        this.ws = new WebSocket(url)
      } catch (err) {
        RuntimeUtil.makeLog('warn', `创建 WS 失败: ${err.message}`, LOG_TAG)
        this.scheduleReconnect()
        return
      }

      this.ws.on('open', () => {
        RuntimeUtil.makeLog('info', 'wechat-ui WS 已连接', LOG_TAG)
      })

      this.ws.on('message', (buf) => {
        try {
          const text = Buffer.isBuffer(buf) ? buf.toString('utf8') : String(buf)
          const packet = JSON.parse(text)
          this.onPacket(packet)
        } catch (err) {
          RuntimeUtil.makeLog('warn', `解析 WS 消息失败: ${err.message}`, LOG_TAG)
        }
      })

      this.ws.on('close', () => {
        RuntimeUtil.makeLog('warn', 'wechat-ui WS 已断开', LOG_TAG)
        this.scheduleReconnect()
      })

      this.ws.on('error', (err) => {
        RuntimeUtil.makeLog('warn', `wechat-ui WS 错误: ${err.message}`, LOG_TAG)
      })
    }

    scheduleReconnect() {
      if (this.stopping || this.reconnectTimer) return
      this.reconnectTimer = setTimeout(() => {
        this.reconnectTimer = null
        this.connectWs()
      }, RECONNECT_MS)
    }

    onPacket(packet) {
      if (!packet || typeof packet !== 'object') return
      if (packet.event === 'pong') return
      if (packet.event === 'new_message') {
        const event = this.createMessageEvent(packet.data || {})
        if (!event) return
        TaskerBase.emitEvent(TASKER, event, AgentRuntime)
        return
      }
      if (packet.event === 'status_change') {
        RuntimeUtil.makeLog('info', `wechat-ui 状态: ${JSON.stringify(packet.data)}`, LOG_TAG)
      }
    }

    createMessageEvent(data) {
      if (!data || typeof data !== 'object') return null
      if (data.is_self) return null

      const chatName = String(data.chat_name || '').trim()
      if (!chatName) return null

      const content = String(data.content || data.summary || '')
      const chatType = String(data.chat_type || '').toLowerCase()
      const senderName = data.sender_name ? String(data.sender_name) : ''
      const isGroup = chatType === 'group' || Boolean(senderName)

      const message = [{ type: 'text', text: content }]
      const payload = {
        message_type: isGroup ? 'group' : 'private',
        sub_type: isGroup ? 'normal' : 'friend',
        message,
        raw_message: content,
        user_id: isGroup ? senderName || chatName : chatName,
        sender: {
          user_id: isGroup ? senderName || chatName : chatName,
          nickname: senderName || chatName,
          card: senderName || chatName
        },
        message_id: String(data.id || `${chatName}_${Date.now()}`),
        wechat_chat_name: chatName,
        wechat_mode: data.mode || null
      }
      if (isGroup) payload.group_id = chatName

      const event = TaskerBase.createEvent(
        {
          post_type: 'message',
          tasker_type: TASKER,
          self_id: this.botId,
          data: payload
        },
        AgentRuntime
      )

      const peer = isGroup
        ? { group_id: chatName, message_type: 'group' }
        : { user_id: chatName, message_type: 'private' }

      event.reply = async (msg) => this.sendMsg(msg, peer)
      event.friend = {
        sendMsg: async (msg) => this.sendMsg(msg, { user_id: chatName, message_type: 'private' })
      }
      event.group = isGroup
        ? {
            group_id: chatName,
            sendMsg: async (msg) => this.sendMsg(msg, { group_id: chatName, message_type: 'group' })
          }
        : null

      return event
    }

    flattenText(msg) {
      if (!msg) return []
      const list = Array.isArray(msg) ? msg : [msg]
      const texts = []
      for (const item of list) {
        if (typeof item === 'string') {
          if (item.trim()) texts.push(item)
          continue
        }
        if (item?.type === 'text' && item.text) texts.push(String(item.text))
        else if (item?.text) texts.push(String(item.text))
        else if (item?.type) texts.push(`[${item.type}]`)
      }
      return texts
    }

    resolveChatName(peer = {}) {
      return String(
        peer.wechat_chat_name ||
          peer.group_id ||
          peer.user_id ||
          peer.chat_name ||
          ''
      ).trim()
    }

    async sendMsg(msg, peer = {}) {
      const chat_name = this.resolveChatName(peer)
      const messages = this.flattenText(msg)
      if (!chat_name || !messages.length) {
        return { ok: false, errors: ['缺少 chat_name 或空消息'] }
      }
      try {
        const result = await AgentRuntime.callSubserver('/api/wechat-ui/send', {
          runtime: 'pyserver',
          method: 'POST',
          body: {
            chat_name,
            messages,
            at_members: peer.at_members || [],
            at_all: Boolean(peer.at_all)
          },
          timeout: 120000
        })
        return result
      } catch (err) {
        RuntimeUtil.makeLog('warn', `发送失败 [${chat_name}]: ${err.message}`, LOG_TAG)
        throw err
      }
    }

    async sendFriendMsg(data, msg) {
      return this.sendMsg(msg, {
        user_id: data.user_id || data.wechat_chat_name,
        message_type: 'private',
        wechat_chat_name: data.wechat_chat_name || data.user_id
      })
    }

    async sendGroupMsg(data, msg) {
      return this.sendMsg(msg, {
        group_id: data.group_id || data.wechat_chat_name,
        message_type: 'group',
        wechat_chat_name: data.wechat_chat_name || data.group_id
      })
    }
  })()
)
