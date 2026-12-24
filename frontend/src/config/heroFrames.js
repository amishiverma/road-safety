export const HERO_FRAMES = {
  FRAME_DIR: '/hero-frames',
  FRAME_PREFIX: 'frame_',
  FRAME_PAD: 4,
  FRAME_EXT: '.jpg',
  TOTAL_FRAMES: 200,
}

export function getHeroFrameUrl(frameNumber) {
  const clamped = Math.max(1, Math.min(HERO_FRAMES.TOTAL_FRAMES, Math.round(frameNumber)))
  const padded = String(clamped).padStart(HERO_FRAMES.FRAME_PAD, '0')
  return `${HERO_FRAMES.FRAME_DIR}/${HERO_FRAMES.FRAME_PREFIX}${padded}${HERO_FRAMES.FRAME_EXT}`
}
