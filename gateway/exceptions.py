"""网关异常。"""


class WechatUiError(Exception):
    """基础异常。"""


class WeChatNotRunningError(WechatUiError):
    pass


class WeChatConnectionError(WechatUiError):
    pass


class WeChatOperationError(WechatUiError):
    pass


class DialogNotFoundError(WechatUiError):
    pass


class NoSuchFriendError(WechatUiError):
    pass


class SendMessageError(WechatUiError):
    pass


class PollerAlreadyRunningError(WechatUiError):
    pass
