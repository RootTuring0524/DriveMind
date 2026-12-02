const names = new Map([
  ['get_vehicle_state', '查询车辆状态'],
  ['set_driver_temperature', '主驾驶空调'],
  ['set_passenger_temperature', '副驾驶空调'],
  ['set_fan_level', '风量'],
  ['set_driver_seat_heating', '座椅加热'],
  ['set_ambient_light', '氛围灯'],
  ['set_media_playback', '媒体播放'],
  ['set_media_volume', '媒体音量'],
])

export function toolLabel(name?: string | null) {
  return names.get(name ?? '') ?? '工具'
}
