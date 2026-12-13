import assert from 'node:assert/strict'
import { test } from 'node:test'

import { IMAGE_SIZES, srcset } from '../app/utils/images.ts'

const photo = {
  url: 'https://api.klarfon.de/media/parts/a.jpg',
  width: 1600,
  variants: [
    { url: 'https://api.klarfon.de/media/parts/a-400w.webp', width: 400 },
    { url: 'https://api.klarfon.de/media/parts/a-800w.webp', width: 800 },
  ],
}

test('srcset offers the small copies and the original, smallest first', () => {
  assert.equal(
    srcset(photo),
    'https://api.klarfon.de/media/parts/a-400w.webp 400w, https://api.klarfon.de/media/parts/a-800w.webp 800w, https://api.klarfon.de/media/parts/a.jpg 1600w',
  )
})

test('without copies (older data) srcset is empty so the browser uses src', () => {
  assert.equal(srcset({ url: '/a.jpg', width: 600 }), undefined)
  assert.equal(srcset({ url: '/a.jpg', width: 600, variants: [] }), undefined)
})

test('sizes match the layout: gallery at most 28rem, cards a column, thumbs 4rem', () => {
  assert.equal(IMAGE_SIZES.gallery, '(min-width: 30rem) 28rem, 100vw')
  assert.match(IMAGE_SIZES.card, /100vw$/)
  assert.equal(IMAGE_SIZES.thumb, '4rem')
})
