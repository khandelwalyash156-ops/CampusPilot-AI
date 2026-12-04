export const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']

export function getKolkataDateTimeInfo(now = new Date()) {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: 'Asia/Kolkata',
    weekday: 'long',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).formatToParts(now)

  const map = {}
  for (const part of parts) {
    map[part.type] = part.value
  }

  const rawHour = map.hour === '24' ? '00' : map.hour || '00'
  const minute = map.minute || '00'
  return {
    weekday: map.weekday || 'Monday',
    hhmm: `${rawHour}:${minute}`,
  }
}

export function getDefaultSelectedWeekday(now = new Date()) {
  const { weekday } = getKolkataDateTimeInfo(now)
  return WEEKDAYS.includes(weekday) ? weekday : 'Monday'
}

export function filterAndSortTimetableForDay(entries, weekday) {
  const target = String(weekday || '').toLowerCase()
  return (entries || [])
    .filter((entry) => String(entry.day_of_week || '').toLowerCase() === target)
    .slice()
    .sort((a, b) => {
      const startCmp = String(a.start_time || '').localeCompare(String(b.start_time || ''))
      if (startCmp !== 0) return startCmp
      return String(a.end_time || '').localeCompare(String(b.end_time || ''))
    })
}

export function getSessionTimeStatus(entry, selectedWeekday, kolkataInfo) {
  if (!kolkataInfo || selectedWeekday !== kolkataInfo.weekday) {
    return 'scheduled'
  }
  const nowTime = kolkataInfo.hhmm
  if (entry.end_time <= nowTime) {
    return 'completed'
  }
  if (entry.start_time <= nowTime && nowTime < entry.end_time) {
    return 'ongoing'
  }
  return 'upcoming'
}

export function formatSessionDuration(startTime, endTime) {
  const [sh, sm] = String(startTime || '0:0').split(':').map(Number)
  const [eh, em] = String(endTime || '0:0').split(':').map(Number)
  const totalMinutes = eh * 60 + em - (sh * 60 + sm)
  if (Number.isNaN(totalMinutes) || totalMinutes <= 0) return ''
  if (totalMinutes % 60 === 0) {
    const hrs = totalMinutes / 60
    return `${hrs} ${hrs === 1 ? 'hr' : 'hrs'}`
  }
  const hrs = +(totalMinutes / 60).toFixed(1)
  return `${hrs} hrs`
}
