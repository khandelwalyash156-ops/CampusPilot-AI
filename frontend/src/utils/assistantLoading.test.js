import test from 'node:test'
import assert from 'node:assert/strict'
import { getAssistantLoadingMessage } from './assistantLoading.js'

test('decision question: Which classes are most important today?', () => {
  assert.equal(
    getAssistantLoadingMessage('Which classes are most important today?', ''),
    'Analyzing your academic situation...'
  )
})

test('decision question: Can I bunk college today?', () => {
  assert.equal(
    getAssistantLoadingMessage('Can I bunk college today?', ''),
    'Analyzing your academic situation...'
  )
})

test('study question: Explain drift velocity.', () => {
  assert.equal(
    getAssistantLoadingMessage('Explain drift velocity.', ''),
    'Searching your study materials...'
  )
})

test('decision question with Applied Physics subject selected still uses decision loading message', () => {
  assert.equal(
    getAssistantLoadingMessage('Which classes are most important today?', '8'),
    'Analyzing your academic situation...'
  )
  assert.equal(
    getAssistantLoadingMessage('Can I bunk college today?', 8),
    'Analyzing your academic situation...'
  )
})

test('general non-study, non-decision message uses general thinking message', () => {
  assert.equal(
    getAssistantLoadingMessage('Hello CampusPilot', ''),
    'CampusPilot is thinking...'
  )
})
