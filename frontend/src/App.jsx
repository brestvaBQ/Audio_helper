import { useEffect, useState } from 'react'
import { uploadAudio } from './api/upload'
import { useRecorder } from './hooks/useRecorder'
import './App.css'

const MOCK_DATA = {
  transcript:
    '我在杭州东站，朋友在西湖龙翔桥地铁站，帮我们找个中间的咖啡店。',
  reply:
    '根据你们的位置，建议在中间区域碰面。首推「星巴克（凤起路店）」，距中点约 320 米；备选「瑞幸咖啡（武林广场店）」约 580 米、「Manner Coffee（延安路店）」约 910 米。',
  pois: [
    { name: '星巴克（凤起路店）', address: '杭州市下城区凤起路 407 号', distance: '320 米' },
    { name: '瑞幸咖啡（武林广场店）', address: '杭州市拱墅区武林广场 B1', distance: '580 米' },
    { name: 'Manner Coffee（延安路店）', address: '杭州市上城区延安路 292 号', distance: '910 米' },
  ],
}

function App() {
  const [isPlaying, setIsPlaying] = useState(false)
  const [uploadStatus, setUploadStatus] = useState('idle')
  const [uploadedFilename, setUploadedFilename] = useState(null)
  const [uploadError, setUploadError] = useState(null)
  const { isRecording, recording, error, startRecording, stopRecording } = useRecorder()

  useEffect(() => {
    if (!recording?.blob) return undefined

    let cancelled = false
    setUploadStatus('uploading')
    setUploadedFilename(null)
    setUploadError(null)

    uploadAudio(recording.blob, recording.mimeType)
      .then((data) => {
        if (cancelled) return
        if (data.success) {
          setUploadedFilename(data.filename)
          setUploadStatus('success')
        } else {
          setUploadError('上传失败，请重试')
          setUploadStatus('error')
        }
      })
      .catch((err) => {
        if (cancelled) return
        const message =
          err.response?.data?.detail ||
          err.message ||
          '上传失败，请确认后端已启动'
        setUploadError(message)
        setUploadStatus('error')
      })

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
    setIsPlaying(true)
    window.alert('语音播放功能下一步实现')
    setIsPlaying(false)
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
            <p className="result-text">{MOCK_DATA.transcript}</p>
          </div>

          <div className="result-block">
            <h3 className="result-label">推荐回复</h3>
            <p className="result-text">{MOCK_DATA.reply}</p>
          </div>

          <div className="result-block">
            <h3 className="result-label">推荐地点（Top 3）</h3>
            <ul className="poi-list">
              {MOCK_DATA.pois.map((poi, index) => (
                <li key={poi.name} className="poi-item">
                  <span className="poi-rank">{index + 1}</span>
                  <div className="poi-info">
                    <span className="poi-name">{poi.name}</span>
                    <span className="poi-address">{poi.address}</span>
                    <span className="poi-distance">距中点 {poi.distance}</span>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <button
          type="button"
          className="play-btn"
          onClick={handlePlayClick}
          disabled={isPlaying}
        >
          <svg className="play-icon" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M8 5.14v13.72a1 1 0 0 0 1.5.86l11.04-6.86a1 1 0 0 0 0-1.72L9.5 4.28A1 1 0 0 0 8 5.14z" />
          </svg>
          播放语音回复
        </button>
      </main>
    </div>
  )
}

export default App
