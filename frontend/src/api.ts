import type {EndForm,OptionId,RecordItem,Report,Role,Session,StorySession} from './data'
import {MODEL_WAIT_MS,ModelResultPending} from './modelWait'
const base = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/,'') + '/api'
const auth = (r:RecordItem) => ({Authorization:`Bearer ${r.token}`})
const inviteKey = 'scamsense.class-invite.v1'
let invitation = ''
try { invitation = sessionStorage.getItem(inviteKey) || '' } catch { /* Storage can be disabled. */ }
export function captureInvitation():boolean {
  const prefix = '#invite='
  if (location.hash.startsWith(prefix)) {
    const encoded = location.hash.slice(prefix.length)
    history.replaceState(history.state, '', '#/desk')
    let value = ''
    try { value = decodeURIComponent(encoded) } catch { /* A malformed link grants no access. */ }
    invitation = /^[A-Za-z0-9_+/=-]{32,128}$/.test(value) ? value : ''
    try {
      if (invitation) sessionStorage.setItem(inviteKey, invitation)
      else sessionStorage.removeItem(inviteKey)
    } catch { /* Keep the invitation in memory for this page. */ }
  }
  return Boolean(invitation)
}
async function checked(path:string, init?:RequestInit, modelCall=false) {
  let res:Response
  try { res = await fetch(base + path, {cache:'no-store', signal:AbortSignal.timeout(15000), ...init}) }
  catch {
    if(modelCall)throw new ModelResultPending()
    throw new Error('训练服务未响应或连接中断。请刷新核对已保存的结果后重试。')
  }
  if (!res.ok) {
    const detail = await res.json().then(v => v.detail).catch(() => '')
    if (modelCall && (res.status === 408 || res.status === 502 || res.status === 504 || (res.status >= 500 && !detail))) {
      throw new ModelResultPending()
    }
    throw new Error(typeof detail === 'string' && detail || `训练服务暂不可用（${res.status}）。请稍后重试。`)
  }
  return res
}
export const health = async ():Promise<{model_configured:boolean; invite_required:boolean}> => (await checked('/health')).json()
export const createSession = async (mode:'dialogue'|'story'):Promise<Pick<RecordItem,'id'|'token'|'created'|'mode'|'title'>> => (await checked(`/sessions?mode=${mode}`,{
  method:'POST', redirect:'error', headers:invitation ? {Authorization:`Bearer ${invitation}`} : {},
})).json()
export const chooseOption = async (r:RecordItem, s:StorySession, option:string, requestId:string):Promise<StorySession> =>
  (await checked(`/sessions/${r.id}/choices`,{method:'POST',headers:{...auth(r),'Content-Type':'application/json'},body:JSON.stringify({request_id:requestId,revision:s.revision,node_id:s.screen.id,option_id:option})})).json()
export async function scoreStory(r: RecordItem): Promise<StorySession> {
  const response = await checked(`/sessions/${r.id}/score`, {
    method: 'POST', headers: auth(r), signal: AbortSignal.timeout(MODEL_WAIT_MS),
  }, true)
  const session = await response.json().catch(() => { throw new ModelResultPending() })
  if (session?.mode !== 'story' || session.id !== r.id) throw new ModelResultPending()
  return session
}
export const getSession = async (r:RecordItem):Promise<Session|StorySession> => (await checked(`/sessions/${r.id}`,{headers:auth(r)})).json()
export const finishSession = async (r:RecordItem, end:EndForm):Promise<Report> => (await checked(`/sessions/${r.id}/finish`,{method:'POST',headers:{...auth(r),'Content-Type':'application/json'},body:JSON.stringify(end)})).json()
export const confirmRegistration = async (r:RecordItem, option:OptionId):Promise<Session> =>
  (await checked(`/sessions/${r.id}/contacts/chen/registration/confirm`,{method:'POST',headers:{...auth(r),'Content-Type':'application/json'},body:JSON.stringify({option_id:option})})).json()
export async function sendTurn(r:RecordItem, role:Role, text:string, requestId:string, progress:(s:string)=>void):Promise<Session> {
  const signal = AbortSignal.timeout(MODEL_WAIT_MS)
  const res = await checked(`/sessions/${r.id}/turns`,{method:'POST',signal,headers:{...auth(r),'Content-Type':'application/json'},body:JSON.stringify({role,text,request_id:requestId})},true)
  const reader = res.body?.getReader()
  if (!reader) throw new ModelResultPending()
  const decode = new TextDecoder(); let pending = ''
  try {
    while (true) {
      const {value,done} = await reader.read().catch(()=>{ throw new ModelResultPending() })
      pending = (pending + decode.decode(value,{stream:!done})).replace(/\r\n/g,'\n')
      let split:number
      while ((split = pending.indexOf('\n\n')) >= 0) {
        const block = pending.slice(0,split); pending = pending.slice(split+2)
        const lines = block.split('\n'), kind = lines.find(s=>s.startsWith('event:'))?.slice(6).trim()
        const data = lines.filter(s=>s.startsWith('data:')).map(s=>s.slice(5).trimStart()).join('\n')
        if (!kind || !data) continue
        let obj
        try { obj = JSON.parse(data) } catch { throw new ModelResultPending() }
        if (!obj || typeof obj !== 'object') throw new ModelResultPending()
        if (kind === 'progress' && typeof obj.text === 'string') progress(obj.text)
        if (kind === 'error') {
          if (obj.wait_for_result || typeof obj.detail !== 'string') throw new ModelResultPending()
          throw new Error(obj.detail)
        }
        if (kind === 'done' && obj.session?.id === r.id && Array.isArray(obj.session.messages)) return obj.session
      }
      if (done) break
    }
    throw new ModelResultPending()
  } finally { reader.releaseLock() }
}
