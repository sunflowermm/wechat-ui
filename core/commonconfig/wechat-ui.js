import ConfigBase from '#infrastructure/commonconfig/commonconfig.js';

export default class WechatUiConfig extends ConfigBase {
  constructor() {
    super({
      name: 'wechat-ui',
      displayName: '微信网关 (纯视觉)',
      description: '子服 wechat-ui：截图 OCR + 键鼠收发（无 DLL 注入）',
      filePath: 'data/wechat-ui/config.yaml',
      fileType: 'yaml',
      defaultTemplatePath: 'subserver/pyserver/apis/wechat-ui/default_config.yaml',
      schema: {
        fields: {
          enabled: { type: 'boolean', label: '启用', default: true, component: 'Switch' },
          self_id: { type: 'string', label: '通道 self_id', default: 'wechat-ui', component: 'Input' },
          'vision.auto_connect': {
            type: 'boolean',
            label: '启动时自动绑窗',
            default: false,
            component: 'Switch'
          },
          'vision.poll_interval': {
            type: 'number',
            label: 'OCR 轮询间隔 (秒)',
            min: 0.5,
            default: 1.5,
            component: 'InputNumber'
          },
          'vision.window_title': {
            type: 'string',
            label: '窗口标题关键字',
            default: '微信',
            component: 'Input'
          },
          'sender.send_delay': {
            type: 'number',
            label: '发送间隔 (秒)',
            min: 0.2,
            default: 0.4,
            component: 'InputNumber'
          },
          'sender.batch_size': {
            type: 'number',
            label: '单次批量上限',
            min: 1,
            default: 5,
            component: 'InputNumber'
          },
          monitor: {
            type: 'array',
            label: '监控对话名',
            itemType: 'string',
            default: ['文件传输助手'],
            component: 'Tags'
          }
        }
      }
    });
  }
}
