import { useEffect, useRef } from 'react'
import { extractYouTubeId } from '../utils/formatters.js'

let ytApiPromise = null

function loadYouTubeIframeApi() {
  if (typeof window === 'undefined') return Promise.resolve(null)
  if (window.YT && window.YT.Player) return Promise.resolve(window.YT)
  if (ytApiPromise) return ytApiPromise

  ytApiPromise = new Promise((resolve) => {
    const prevReady = window.onYouTubeIframeAPIReady
    window.onYouTubeIframeAPIReady = () => {
      if (typeof prevReady === 'function') prevReady()
      resolve(window.YT)
    }

    const existing = document.querySelector('script[src="https://www.youtube.com/iframe_api"]')
    if (!existing) {
      const script = document.createElement('script')
      script.src = 'https://www.youtube.com/iframe_api'
      script.async = true
      document.head.appendChild(script)
    }
  })

  return ytApiPromise
}

export default function YouTubeSyncPlayer({ url, seekTime, onTimeUpdate, className = '' }) {
  const hostRef = useRef(null)
  const playerRef = useRef(null)
  const pollRef = useRef(null)
  const onTimeUpdateRef = useRef(onTimeUpdate)
  const pendingSeekRef = useRef(null)
  const videoId = extractYouTubeId(url)

  useEffect(() => {
    onTimeUpdateRef.current = onTimeUpdate
  }, [onTimeUpdate])

  useEffect(() => {
    if (!videoId || !hostRef.current) return undefined
    let disposed = false
    const containerEl = hostRef.current

    function stopPolling() {
      if (pollRef.current) {
        clearInterval(pollRef.current)
        pollRef.current = null
      }
    }

    function startPolling() {
      stopPolling()
      pollRef.current = setInterval(() => {
        const player = playerRef.current
        if (!player || typeof player.getCurrentTime !== 'function') return
        const sec = player.getCurrentTime()
        if (Number.isFinite(sec)) {
          onTimeUpdateRef.current?.(Math.floor(sec))
        }
      }, 250)
    }

    loadYouTubeIframeApi().then((YT) => {
      if (disposed || !YT || !YT.Player || !containerEl) return

      const mountNode = document.createElement('div')
      mountNode.style.width = '100%'
      mountNode.style.height = '100%'
      containerEl.innerHTML = ''
      containerEl.appendChild(mountNode)

      playerRef.current = new YT.Player(mountNode, {
        width: '100%',
        height: '100%',
        videoId,
        playerVars: {
          rel: 0,
          modestbranding: 1,
          playsinline: 1,
        },
        events: {
          onReady: (event) => {
            if (disposed) return
            if (pendingSeekRef.current != null) {
              event.target.seekTo(pendingSeekRef.current, true)
              pendingSeekRef.current = null
            }
          },
          onStateChange: (event) => {
            if (disposed) return
            if (event.data === YT.PlayerState.PLAYING) {
              startPolling()
            } else {
              stopPolling()
              if (typeof event.target.getCurrentTime === 'function') {
                const sec = event.target.getCurrentTime()
                if (Number.isFinite(sec)) {
                  onTimeUpdateRef.current?.(Math.floor(sec))
                }
              }
            }
          },
        },
      })
    })

    return () => {
      disposed = true
      stopPolling()
      if (playerRef.current && typeof playerRef.current.destroy === 'function') {
        try {
          playerRef.current.destroy()
        } catch {
          // ignore destroy errors during fast unmount
        }
      }
      playerRef.current = null
      containerEl.innerHTML = ''
    }
  }, [videoId])

  useEffect(() => {
    if (seekTime == null) return
    const targetSec = typeof seekTime === 'object' ? Number(seekTime.sec) : Number(seekTime)
    if (!Number.isFinite(targetSec)) return

    const player = playerRef.current
    if (player && typeof player.seekTo === 'function') {
      player.seekTo(targetSec, true)
    } else {
      pendingSeekRef.current = targetSec
    }
  }, [seekTime])

  if (!videoId) return null

  return (
    <div
      ref={hostRef}
      className={`h-full w-full overflow-hidden bg-[#14161B] ${className}`}
      aria-label="YouTube synchronized dashcam player"
    />
  )
}
