import test from 'node:test'
import assert from 'node:assert/strict'
import {
  filterAndSortTimetableForDay,
  formatSessionDuration,
  getDefaultSelectedWeekday,
  getKolkataDateTimeInfo,
  getSessionTimeStatus,
} from './timetable.js'

test('getKolkataDateTimeInfo uses Asia/Kolkata timezone across UTC boundaries', () => {
  // 2026-12-06 20:00 UTC == 2026-12-07 01:30 IST (Monday)
  const utcLateSunday = new Date('2026-12-06T20:00:00.000Z')
  const info = getKolkataDateTimeInfo(utcLateSunday)
  assert.equal(info.weekday, 'Monday')
  assert.equal(info.hhmm, '01:30')
  assert.equal(getDefaultSelectedWeekday(utcLateSunday), 'Monday')

  // Sunday in IST falls back to Monday
  const sundayIst = new Date('2026-12-06T06:00:00.000Z')
  assert.equal(getKolkataDateTimeInfo(sundayIst).weekday, 'Sunday')
  assert.equal(getDefaultSelectedWeekday(sundayIst), 'Monday')
})

test('filterAndSortTimetableForDay orders by start_time and preserves labs & activities', () => {
  const entries = [
    { id: 3, title: 'Mentoring', day_of_week: 'Tuesday', start_time: '14:50', end_time: '15:50', subject_id: null },
    { id: 1, title: 'IC', day_of_week: 'Tuesday', start_time: '08:45', end_time: '09:45', subject_id: 11 },
    { id: 2, title: 'MAC Lab', day_of_week: 'Monday', start_time: '08:45', end_time: '10:45', subject_id: 3 },
  ]

  const tuesday = filterAndSortTimetableForDay(entries, 'Tuesday')
  assert.equal(tuesday.length, 2)
  assert.equal(tuesday[0].title, 'IC')
  assert.equal(tuesday[1].title, 'Mentoring')
  assert.equal(tuesday[1].subject_id, null)

  const monday = filterAndSortTimetableForDay(entries, 'Monday')
  assert.equal(monday.length, 1)
  assert.equal(formatSessionDuration(monday[0].start_time, monday[0].end_time), '2 hrs')
})

test('getSessionTimeStatus classifies completed, ongoing, upcoming, and other days', () => {
  const kolkata = { weekday: 'Monday', hhmm: '09:30' }
  assert.equal(
    getSessionTimeStatus({ start_time: '08:45', end_time: '09:30' }, 'Monday', kolkata),
    'completed'
  )
  assert.equal(
    getSessionTimeStatus({ start_time: '08:45', end_time: '10:45' }, 'Monday', kolkata),
    'ongoing'
  )
  assert.equal(
    getSessionTimeStatus({ start_time: '11:00', end_time: '12:00' }, 'Monday', kolkata),
    'upcoming'
  )
  assert.equal(
    getSessionTimeStatus({ start_time: '08:45', end_time: '09:30' }, 'Tuesday', kolkata),
    'scheduled'
  )
})
