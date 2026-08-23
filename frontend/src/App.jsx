import { useEffect, useRef, useState } from 'react'
import { recognizeAudio } from './api/asr'
import { extractInfo } from './api/extract'
import { finalizeReply } from './api/finalize'
import { searchPlaces } from './api/search'
import { uploadAudio } from './api/upload'
import { useRecorder } from './hooks/useRecorder'
import { createAudioUrlFromBase64 } from './utils/audio'
import './App.css'

function getErrorMessage(err, fallback) {
  const detail = err.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0) {
    return detail[0]?.msg || fallback
  }
  return err.message || fallback
}

function App() {
  const [isPlaying, setIsPlaying] = useState(false)
  const [uploadStatus, setUploadStatus] = useState('idle')
  const [uploadedFilename, setUploadedFilename] = useState(null)
  const [uploadError, setUploadError] = useState(null)
  const [asrStatus, setAsrStatus] = useState('idle')
  const [transcript, setTranscript] = useState(null)
  const [asrError, setAsrError] = useState(null)
  const [extractStatus, setExtractStatus] = useState('idle')
  const [extracted, setExtracted] = useState(null)
  const [extractError, setExtractError] = useState(null)
  const [searchStatus, setSearchStatus] = useState('idle')
  const [searchResult, setSearchResult] = useState(null)
  const [searchError, setSearchError] = useState(null)
  const [finalizeStatus, setFinalizeStatus] = useState('idle')
  const [replyText, setReplyText] = useState(null)
  const [replyAudioUrl, setReplyAudioUrl] = useState(null)
  const [finalizeError, setFinalizeError] = useState(null)
  const replyAudioRef = useRef(null)
  const replyAudioUrlRef = useRef(null)
  const { isRecording, recording, error, startRecording, stopRecording } = useRecorder()

  useEffect(() => {
    return () => {
      if (replyAudioUrlRef.current) {
        URL.revokeObjectURL(replyAudioUrlRef.current)
      }
    }
  }, [])

  useEffect(() => {
    if (!replyAudioUrl || !replyAudioRef.current) return undefined

    const audio = replyAudioRef.current
    setIsPlaying(true)

    const playPromise = audio.play()
    if (playPromise) {
      playPromise
        .catch(() => {
          setIsPlaying(false)
        })
    }

    const handleEnded = () => setIsPlaying(false)
    audio.addEventListener('ended', handleEnded)

    return () => {
      audio.removeEventListener('ended', handleEnded)
    }
  }, [replyAudioUrl])

  useEffect(() => {
    if (!recording?.blob) return undefined

    let cancelled = false

    const run = async () => {
      setUploadStatus('uploading')
      setUploadedFilename(null)
      setUploadError(null)
      setAsrStatus('idle')
      setTranscript(null)
      setAsrError(null)
      setExtractStatus('idle')
      setExtracted(null)
      setExtractError(null)
      setSearchStatus('idle')
      setSearchResult(null)
      setSearchError(null)
      setFinalizeStatus('idle')
      setReplyText(null)
      setFinalizeError(null)

      if (replyAudioUrlRef.current) {
        URL.revokeObjectURL(replyAudioUrlRef.current)
        replyAudioUrlRef.current = null
      }
      setReplyAudioUrl(null)

      let uploadCompleted = false
      let asrCompleted = false
      let extractCompleted = false
      let searchCompleted = false

      try {
        const uploadData = await uploadAudio(recording.blob, recording.mimeType)
        if (cancelled) return

        if (!uploadData.success) {
          setUploadError('上传失败，请重试')
          setUploadStatus('error')
          return
        }

        uploadCompleted = true
        setUploadedFilename(uploadData.filename)
        setUploadStatus('success')

        setAsrStatus('pending')
        const asrData = await recognizeAudio(recording.blob, recording.mimeType)
        if (cancelled) return

        asrCompleted = true
        setTranscript(asrData.text)
        setAsrStatus('success')

        setExtractStatus('pending')
        const extractData = await extractInfo(asrData.text)
        if (cancelled) return

        extractCompleted = true
        setExtracted(extractData)
        setExtractStatus('success')

        setSearchStatus('pending')
        const placesData = await searchPlaces(extractData)
        if (cancelled) return

        searchCompleted = true
        setSearchResult(placesData)
        setSearchStatus('success')

        setFinalizeStatus('pending')
        const finalizeData = await finalizeReply({
          midpoint: placesData.midpoint,
          pois: placesData.pois,
          category: extractData.category,
        })
        if (cancelled) return

        const audioUrl = createAudioUrlFromBase64(
          finalizeData.audio_base64,
          finalizeData.audio_mime,
        )
        replyAudioUrlRef.current = audioUrl
        setReplyText(finalizeData.reply_text)
        setReplyAudioUrl(audioUrl)
        setFinalizeStatus('success')
      } catch (err) {
        if (cancelled) return

        const message = getErrorMessage(err, '处理失败，请重试')
        if (searchCompleted) {
          setFinalizeError(message)
          setFinalizeStatus('error')
        } else if (extractCompleted) {
          setSearchError(message)
          setSearchStatus('error')
        } else if (asrCompleted) {
          setExtractError(message)
          setExtractStatus('error')
        } else if (uploadCompleted) {
          setAsrError(message)
          setAsrStatus('error')
        } else {
          setUploadError(message)
          setUploadStatus('error')
        }
      }
    }

    run()

    return () => {
      cancelled = true
    }
  }, [recording])

  const handlePointerDown = (event) => {
    event.preventDefault()
    startRecording()
  }

  const handlePointerUp = () => {
    if (isRecording) {
      stopRecording()
    }
  }

  const handlePlayClick = () => {
    if (!replyAudioRef.current) return
    setIsPlaying(true)
    replyAudioRef.current.currentTime = 0
    replyAudioRef.current.play().catch(() => {
      setIsPlaying(false)
    })
  }

  return (
    <div className="app">
      <header className="app-header">
        <h1 className="app-title">语音约碰面</h1>
        <p className="app-subtitle">说出两个地点，帮你找中间的碰面好去处</p>
      </header>

      <main className="app-main">
        <button
          type="button"
          className={`record-btn${isRecording ? ' record-btn--active' : ''}`}
          onPointerDown={handlePointerDown}
          onPointerUp={handlePointerUp}
          onPointerLeave={handlePointerUp}
          onPointerCancel={handlePointerUp}
          onContextMenu={(event) => event.preventDefault()}
          aria-label={isRecording ? '正在录音，松开结束' : '按住说话'}
          aria-pressed={isRecording}
        >
          <span className={`record-btn-inner${isRecording ? ' recording' : ''}`}>
            <svg className="record-icon" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M12 14a3 3 0 0 0 3-3V5a3 3 0 1 0-6 0v6a3 3 0 0 0 3 3z" />
              <path d="M19 11a1 1 0 1 0-2 0 5 5 0 0 1-10 0 1 1 0 1 0-2 0 7 7 0 0 0 6 6.92V21H9a1 1 0 1 0 0 2h6a1 1 0 1 0 0-2h-2v-3.08A7 7 0 0 0 19 11z" />
            </svg>
          </span>
          <span className={`record-label${isRecording ? ' recording' : ''}`}>
            {isRecording ? '录制中，松开结束' : '按住说话'}
          </span>
        </button>

        {(recording || error) && (
          <section className="recording-panel" aria-label="录音预览">
            <h2 className="result-heading">本次录音</h2>

            {error && <p className="recording-error">{error}</p>}

            {recording && (
              <>
                <dl className="recording-meta">
                  <div className="recording-meta-item">
                    <dt>格式</dt>
                    <dd>{recording.mimeType}</dd>
                  </div>
                  <div className="recording-meta-item">
                    <dt>时长</dt>
                    <dd>{recording.durationLabel}</dd>
                  </div>
                  <div className="recording-meta-item">
                    <dt>大小</dt>
                    <dd>{recording.sizeLabel}</dd>
                  </div>
                </dl>
                <audio
                  className="recording-player"
                  controls
                  src={recording.url}
                  preload="metadata"
                >
                  您的浏览器不支持音频播放
                </audio>
              </>
            )}
          </section>
        )}

        <section className="result-panel" aria-label="识别与推荐结果">
          <h2 className="result-heading">识别与推荐</h2>

          <div className="result-block">
            <h3 className="result-label">上传状态</h3>
            {uploadStatus === 'uploading' && (
              <p className="result-text">正在上传到服务器…</p>
            )}
            {uploadStatus === 'success' && uploadedFilename && (
              <p className="result-text">
                上传成功，服务器文件名：
                <span className="upload-filename">{uploadedFilename}</span>
              </p>
            )}
            {uploadStatus === 'error' && uploadError && (
              <p className="recording-error">{uploadError}</p>
            )}
            {uploadStatus === 'idle' && (
              <p className="result-text result-text--muted">录完音后将自动上传</p>
            )}
          </div>

          <div className="result-block">
            <h3 className="result-label">识别文字</h3>
            {asrStatus === 'pending' && (
              <p className="result-text">正在识别语音…</p>
            )}
            {asrStatus === 'success' && transcript && (
              <p className="result-text">{transcript}</p>
            )}
            {asrStatus === 'error' && asrError && (
              <p className="recording-error">{asrError}</p>
            )}
            {asrStatus === 'idle' && uploadStatus !== 'success' && (
              <p className="result-text result-text--muted">上传成功后将自动识别</p>
            )}
          </div>

          <div className="result-block">
            <h3 className="result-label">提取信息</h3>
            {extractStatus === 'pending' && (
              <p className="result-text">正在提取地址和意图…</p>
            )}
            {extractStatus === 'success' && extracted && (
              <dl className="extract-info">
                <div className="extract-info-item">
                  <dt>我的地址</dt>
                  <dd>{extracted.address_a}</dd>
                </div>
                <div className="extract-info-item">
                  <dt>朋友地址</dt>
                  <dd>{extracted.address_b}</dd>
                </div>
                <div className="extract-info-item">
                  <dt>碰面意图</dt>
                  <dd>{extracted.category}</dd>
                </div>
              </dl>
            )}
            {extractStatus === 'error' && extractError && (
              <p className="recording-error">{extractError}</p>
            )}
            {extractStatus === 'idle' && asrStatus !== 'success' && (
              <p className="result-text result-text--muted">识别成功后将自动提取</p>
            )}
          </div>

          <div className="result-block">
            <h3 className="result-label">推荐地点（Top 3）</h3>
            {searchStatus === 'pending' && (
              <p className="result-text">正在搜索中点附近的地点…</p>
            )}
            {searchStatus === 'success' && searchResult?.pois?.length > 0 && (
              <ul className="poi-list">
                {searchResult.pois.map((poi, index) => (
                  <li key={`${poi.name}-${index}`} className="poi-item">
                    <span className="poi-rank">{index + 1}</span>
                    <div className="poi-info">
                      <span className="poi-name">{poi.name}</span>
                      <span className="poi-address">{poi.address}</span>
                    </div>
                  </li>
                ))}
              </ul>
            )}
            {searchStatus === 'error' && searchError && (
              <p className="recording-error">{searchError}</p>
            )}
            {searchStatus === 'idle' && extractStatus !== 'success' && (
              <p className="result-text result-text--muted">提取成功后将自动搜索地点</p>
            )}
          </div>

          <div className="result-block">
            <h3 className="result-label">推荐回复</h3>
            {finalizeStatus === 'pending' && (
              <p className="result-text">正在生成播报语并合成语音…</p>
            )}
            {finalizeStatus === 'success' && replyText && (
              <p className="result-text">{replyText}</p>
            )}
            {finalizeStatus === 'error' && finalizeError && (
              <p className="recording-error">{finalizeError}</p>
            )}
            {finalizeStatus === 'idle' && searchStatus !== 'success' && (
              <p className="result-text result-text--muted">搜索成功后将自动生成播报</p>
            )}
          </div>
        </section>

        <button
          type="button"
          className="play-btn"
          onClick={handlePlayClick}
          disabled={!replyAudioUrl || isPlaying}
        >
          <svg className="play-icon" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M8 5.14v13.72a1 1 0 0 0 1.5.86l11.04-6.86a1 1 0 0 0 0-1.72L9.5 4.28A1 1 0 0 0 8 5.14z" />
          </svg>
          {isPlaying ? '正在播放…' : '播放语音回复'}
        </button>

        {replyAudioUrl && (
          <audio ref={replyAudioRef} src={replyAudioUrl} preload="auto" className="reply-audio" />
        )}
      </main>
    </div>
  )
}

export default App
