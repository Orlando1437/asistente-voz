import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'

// jsdom no trae estas API del navegador.
class ResizeObserverFalso {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal('ResizeObserver', ResizeObserverFalso)
window.matchMedia = (media: string) =>
  ({ matches: false, media, addEventListener() {}, removeEventListener() {} }) as unknown as MediaQueryList

afterEach(() => {
  cleanup()
  localStorage.clear()
})
