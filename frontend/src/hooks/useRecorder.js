import { useCallback, useEffect, useRef, useState } from 'react'

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function getSupportedMimeType() {
  const candidates = ['audio/webm;codecs=opus', 'audio/webm']
  return candidates.find((type) => MediaRecorder.isTypeSupported(type)) ?? ''
}

function getAudioDuration(blob) {
  return new Promise((resolve) => {
    const tempUrl = URL.createObjectURL(blob)
    const audio = new Audio()

    audio.preload = 'metadata'
    audio.onloadedmetadata = () => {
      URL.revokeObjectURL(tempUrl)
      resolve(Number.isFinite(audio.duration) ? audio.duration : null)
    }
    audio.onerror = () => {
      URL.revokeObjectURL(tempUrl)
      resolve(null)
    }
    audio.src = tempUrl
  })
}

export function useRecorder() {
  const [isRecording, setIsRecording] = useState(false)
  const [recording, setRecording] = useState(null)
  const [error, setError] = useState(null)

  const mediaRecorderRef = useRef(null)
  const streamRef = useRef(null)
  const chunksRef = useRef([])
  const objectUrlRef = useRef(null)
  const isStartingRef = useRef(false)

  const stopStream = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => track.stop())
    streamRef.current = null
  }, [])

  const revokeObjectUrl = useCallback(() => {
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current)
      objectUrlRef.current = null
    }
  }, [])

  const startRecording = useCallback(async () => {
    if (isRecording || isStartingRef.current) return

    isStartingRef.current = true
    setError(null)

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      streamRef.current = stream
      chunksRef.current = []

      const mimeType = getSupportedMimeType()
      const recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream)

      mediaRecorderRef.current = recorder

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          chunksRef.current.push(event.data)
        }
      }

      recorder.onstop = async () => {
        stopStream()

        const blobType = recorder.mimeType || mimeType || 'audio/webm'
        const blob = new Blob(chunksRef.current, { type: blobType })

        revokeObjectUrl()
        const url = URL.createObjectURL(blob)
        objectUrlRef.current = url

        const duration = await getAudioDuration(blob)

        setRecording({
          blob,
          url,
          mimeType: blobType,
          size: blob.size,
          sizeLabel: formatBytes(blob.size),
          duration,
          durationLabel:
            duration != null ? `${duration.toFixed(1)} 秒` : '无法读取',
        })
        setIsRecording(false)
        isStartingRef.current = false
      }

      recorder.onerror = () => {
        setError('录音过程中发生错误')
        setIsRecording(false)
        isStartingRef.current = false
        stopStream()
      }

      recorder.start()
      setIsRecording(true)
      isStartingRef.current = false
    } catch (err) {
      isStartingRef.current = false
      setIsRecording(false)
      stopStream()

      if (err instanceof DOMException && err.name === 'NotAllowedError') {
        setError('麦克风权限被拒绝，请在浏览器设置中允许访问')
      } else {
        setError(err instanceof Error ? err.message : '无法启动录音')
      }
    }
  }, [isRecording, revokeObjectUrl, stopStream])

  const stopRecording = useCallback(() => {
    const recorder = mediaRecorderRef.current
    if (recorder && recorder.state === 'recording') {
      recorder.stop()
    }
  }, [])

  useEffect(() => {
    return () => {
      revokeObjectUrl()
      stopStream()
      if (mediaRecorderRef.current?.state === 'recording') {
        mediaRecorderRef.current.stop()
      }
    }
  }, [revokeObjectUrl, stopStream])

  return {
    isRecording,
    recording,
    error,
    startRecording,
    stopRecording,
  }
}
