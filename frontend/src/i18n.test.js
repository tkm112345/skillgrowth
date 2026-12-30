import { describe, expect, it } from 'vitest'

import { pickInitialLocale } from './i18n'
import en from './locales/en.json'
import zhCN from './locales/zh-CN.json'

describe('pickInitialLocale', () => {
  it('keeps a saved preference regardless of the browser language', () => {
    expect(pickInitialLocale('en', ['ja-JP'])).toBe('en')
    expect(pickInitialLocale('ja', ['en-US'])).toBe('ja')
  })

  it('picks Japanese on first run when the browser prefers Japanese', () => {
    expect(pickInitialLocale(null, ['ja-JP', 'en-US'])).toBe('ja')
    expect(pickInitialLocale(null, ['ja'])).toBe('ja')
  })

  it('picks Simplified Chinese on first run for zh-CN/zh-SG/zh-Hans browsers', () => {
    expect(pickInitialLocale(null, ['zh-CN', 'en-US'])).toBe('zh-CN')
    expect(pickInitialLocale(null, ['zh-SG'])).toBe('zh-CN')
    expect(pickInitialLocale(null, ['zh-Hans'])).toBe('zh-CN')
    expect(pickInitialLocale(null, ['zh-Hans-CN'])).toBe('zh-CN')
  })

  it('falls back to English for Traditional Chinese, which is not translated yet', () => {
    expect(pickInitialLocale(null, ['zh-TW'])).toBe('en')
    expect(pickInitialLocale(null, ['zh-HK'])).toBe('en')
    expect(pickInitialLocale(null, ['zh-Hant'])).toBe('en')
    expect(pickInitialLocale(null, ['zh'])).toBe('en')
  })

  it('falls back to English for any other or missing browser language', () => {
    expect(pickInitialLocale(null, ['en-US', 'ja-JP'])).toBe('en')
    expect(pickInitialLocale(null, ['fr'])).toBe('en')
    expect(pickInitialLocale(null, [])).toBe('en')
    expect(pickInitialLocale(null)).toBe('en')
  })
})

describe('zh-CN locale', () => {
  function collectKeys(node, prefix = '') {
    if (Array.isArray(node)) {
      return node.flatMap((item, i) => collectKeys(item, `${prefix}[${i}]`))
    }
    if (node && typeof node === 'object') {
      return Object.entries(node).flatMap(([key, value]) =>
        collectKeys(value, prefix ? `${prefix}.${key}` : key),
      )
    }
    return [prefix]
  }

  it('has exactly the same keys as en.json', () => {
    expect(collectKeys(zhCN).sort()).toEqual(collectKeys(en).sort())
  })
})
