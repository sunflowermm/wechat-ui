import ListenerBase from '#infrastructure/listener/base.js'
import { errorHandler, ErrorCodes } from '#utils/error-handler.js'

export default class WechatUiEvent extends ListenerBase {
  constructor() {
    super('wechatui')
  }

  async init() {
    const bot = this.bot || AgentRuntime
    bot.on('wechatui.message', (e) => this.handleEvent(e))
  }

  normalizeEventBase(e) {
    e.bot = e.bot || (e.self_id ? AgentRuntime[e.self_id] : AgentRuntime.wechatui)
    if (!e.bot) {
      AgentRuntime.makeLog('warn', `AgentRuntime 对象不存在，忽略事件：${e.self_id}`, e.self_id)
      return false
    }
    this.ensureEventId(e)
    if (!this.markProcessed(e)) {
      AgentRuntime.makeLog('debug', `事件已处理，跳过：${e.event_id}`, e.self_id)
      return false
    }
    this.markTasker(e, { isWechatUi: true })
    return true
  }

  setupReplyMethod(e) {
    if (e.reply || !e.bot) return
    e.reply = async (msg = '') => {
      if (!msg) return false
      try {
        if (e.group?.sendMsg) return await e.group.sendMsg(msg)
        if (e.friend?.sendMsg) return await e.friend.sendMsg(msg)
        if (e.bot?.tasker?.sendMsg) {
          return await e.bot.tasker.sendMsg(msg, {
            group_id: e.group_id,
            user_id: e.user_id,
            wechat_chat_name: e.wechat_chat_name || e.group_id || e.user_id,
            message_type: e.message_type
          })
        }
        AgentRuntime.makeLog('warn', '无法发送消息：找不到合适的发送方法', e.self_id)
        return false
      } catch (error) {
        errorHandler.handle(
          error,
          { context: 'WechatUiEvent.setupReplyMethod', selfId: e.self_id, code: ErrorCodes.SYSTEM_ERROR },
          true
        )
        return false
      }
    }
  }

  async handleEvent(e) {
    try {
      if (!this.normalizeEventBase(e)) return
      if (e.post_type === 'message') this.setupReplyMethod(e)
      await this.plugins.deal(e)
    } catch (error) {
      errorHandler.handle(
        error,
        { context: 'WechatUiEvent.handleEvent', selfId: e?.self_id, code: ErrorCodes.SYSTEM_ERROR },
        true
      )
      AgentRuntime.makeLog('error', `处理 wechatui 事件失败: ${error.message}`, e?.self_id, error)
    }
  }
}
