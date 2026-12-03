// The formal host supplies the selected mode and public settings before the cockpit mounts.
export type HostDetails = {
  mode: 'dev' | 'contest' | 'live'
  authenticated: boolean
  playback: 'local' | 'cloud' | 'disabled'
  music: boolean
  mapKey: string
}

let details: HostDetails | undefined

export function hostDetails() {
  return details
}

export async function readHost(): Promise<HostDetails | undefined> {
  const response = await fetch('/api/v2/host', { cache: 'no-store' })
  const formal = document.querySelector('meta[name="drivemind-host"][content="formal"]')
  if (response.status === 404 && !formal && details === undefined) return undefined // legacy loopback workbench
  if (!response.ok) throw new Error('无法读取座舱服务配置。')
  const host = await response.json() as HostDetails
  if (!['dev', 'contest', 'live'].includes(host.mode) || !['local', 'cloud', 'disabled'].includes(host.playback)
      || typeof host.authenticated !== 'boolean' || typeof host.music !== 'boolean' || typeof host.mapKey !== 'string') {
    throw new Error('座舱服务返回无效配置。')
  }
  details = host
  return host
}
