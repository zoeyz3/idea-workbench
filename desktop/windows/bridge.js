// A new document gets its own request namespace, including after switching accounts.
function windowsPipe() {
  const channel = window.chrome.webview
  const replies = new Map()
  channel.addEventListener('message', async ({data}) => {
    if (data === 'flush') {
      let saved = false
      try { saved = await macFlush() } finally {
        channel.postMessage(saved ? 'saved' : 'unsaved')
      }
      return
    }
    const id = data.slice(0, 36)
    const callback = replies.get(id)
    if (!callback) return
    replies.delete(id)
    try { callback.resolve(JSON.parse(data.slice(36))) }
    catch { callback.reject(Error('本机引擎没有响应，请重新打开应用。')) }
  })
  document.addEventListener('keydown', e => {
    if (!e.ctrlKey || e.altKey || e.isComposing || loading) return
    const key = e.key.toLowerCase()
    const fn = e.shiftKey ? (key === 'a' && actions.agentGuide) :
      ({',': actions.settings, n: macNew, l: actions.catalog})[key]
    if (fn) { e.preventDefault(); fn() }
  })
  return {
    postMessage(message) {
      const id = crypto.randomUUID()
      // The first 36 characters are a UUID. The next character selects native handling.
      const kind = message.op === 'copyAgentGuide' ? 'C' : message.op === 'export' ? 'E' : 'R'
      return new Promise((resolve, reject) => {
        replies.set(id, {resolve, reject})
        try { channel.postMessage(id + kind + (kind === 'R' ? JSON.stringify(message) : message.text)) }
        catch (error) { replies.delete(id); reject(error) }
      })
    }
  }
}
