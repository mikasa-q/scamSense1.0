const descriptions = {
  classroom: '教室长窗外是钟楼和银杏，课桌上摊着笔记，旁边放着收到消息的手机。',
  window: '王宇站在窗前翻看手机。树影落在靠窗的木桌上。',
  consultant: '陈浩坐在公告板前，面前的电脑、意向卡和茶杯映着斜阳。',
  fair: '阳光穿过校招展厅的桁架，林悦从绿色展台后递出手册。',
  library: '晚霞染亮校园钟楼，湖面映着金光，图书馆桌上的手机靠在摊开的手记旁。',
  careers: '就业中心的公告栏前摆着查询电脑，桌上的文件沐着暖光。',
  duty: '就业中心值班室亮着桌灯，窗外钟楼的灯和月牙映在湖面上。',
  night: '晚自习的窗外升起月牙，台灯照着刚收到消息的手机。',
  evidence: '月光下的自习室里，两份材料和手机并排放在灯下，等待对照。',
  study: '次日的晨光洒在自习室书桌上，摊开的手记旁放着一杯茶。',
  gate: '次日早晨，王宇拿着手机等在教学楼外，树旁停着几辆自行车。',
} as const

export type StoryCel = keyof typeof descriptions
export const descriptionFor = (cel: StoryCel) => descriptions[cel]

const scenes: Record<string, StoryCel | undefined> = {
  forward: 'classroom', source: 'window', intake: 'consultant', terms: 'consultant', booth: 'fair',
  weigh: 'library', callback: 'consultant', desk: 'careers', group: 'night', official: 'careers',
  correction: 'night', pause: 'study', papertrail: 'consultant',
  fee_notice: 'night', compare_receipts: 'evidence', fee_check: 'duty', peer: 'gate',
  refund: 'night', recovery: 'duty', loss_reported: 'study', loss_open: 'study',
}

export function storyCel(version: string, node: string): StoryCel | undefined {
  if (version !== 'campus-forward.v1' && version !== 'campus-forward.v2') return
  if (version === 'campus-forward.v2' && node === 'correction') return 'gate'
  return Object.hasOwn(scenes, node) ? scenes[node] : undefined
}
