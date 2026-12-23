export class ApiError extends Error {}

const explain = (status: number) => (status === 413 ? 'This file is too large to send.' : 'Nuqta did not answer. Check that it is still running.')

async function read(r: Response) {
  const data = await r.json().catch(() => null)
  if (!r.ok) throw new ApiError(data?.error ?? explain(r.status))
  return data
}

/** Call the local server. A body makes it a POST unless `method` says otherwise. */
export async function api<T = any>(path: string, body?: unknown, method?: string, signal?: AbortSignal): Promise<T> {
  try {
    const r = await fetch(`/api/${path}`, {
      method: method ?? (body === undefined ? 'GET' : 'POST'),
      headers: { 'X-Nuqta': '1', ...(body === undefined ? {} : { 'Content-Type': 'application/json' }) },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    })
    return await read(r)
  } catch (e) {
    if (e instanceof ApiError || (e as Error).name === 'AbortError') throw e
    throw new ApiError(explain(0))
  }
}

/** Upload one file and report how much has been sent (0 to 1). */
export function upload(file: File, onProgress: (part: number) => void): Promise<any> {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest()
    x.open('POST', '/api/upload')
    x.setRequestHeader('X-Nuqta', '1')
    x.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total)
    x.onerror = () => reject(new ApiError(explain(0)))
    x.onload = () => {
      let data: any = null
      try {
        data = JSON.parse(x.responseText)
      } catch {
        /* not JSON: handled below */
      }
      if (x.status >= 200 && x.status < 300 && data) resolve(data)
      else reject(new ApiError(data?.error ?? explain(x.status)))
    }
    const form = new FormData()
    form.append('file', file)
    x.send(form)
  })
}

export function download(file: { url: string; name: string }) {
  const a = document.createElement('a')
  a.href = file.url
  a.download = file.name
  document.body.append(a)
  a.click()
  a.remove()
}
