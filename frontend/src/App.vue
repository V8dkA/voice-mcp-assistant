<template>
  <div class="card">
    <h1>语音助手</h1>
    <div :class="['status', statusClass]">{{ statusText }}</div>
    <button
      type="button"
      class="btn-record"
      :class="{ recording: isRecording }"
      :disabled="isProcessing"
      @click="toggleRecord"
      aria-label="录音"
    >
      {{ isRecording ? '停' : '录' }}
    </button>

    <section v-if="result.steps && result.steps.length" class="steps-section">
      <h2 class="steps-title">每一步输入 / 输出</h2>
      <div
        v-for="s in result.steps"
        :key="s.step"
        class="step-block"
      >
        <div class="step-head">
          <span class="step-num">{{ s.step }}.</span>
          <span class="step-name">{{ s.name }}</span>
        </div>
        <div class="step-row">
          <span class="step-label">输入</span>
          <pre class="step-content">{{ s.input }}</pre>
        </div>
        <div class="step-row">
          <span class="step-label">输出</span>
          <pre class="step-content">{{ s.output }}</pre>
        </div>
      </div>
    </section>

    <div v-else-if="result.text || result.reply_text" class="text-block">
      <label>识别文本</label>
      <div>{{ result.text || '(空)' }}</div>
      <label style="margin-top:8px">回复</label>
      <div>{{ result.reply_text || '(空)' }}</div>
    </div>

    <audio
      v-if="audioUrl"
      ref="audioEl"
      :src="audioUrl"
      controls
      @ended="onPlayEnded"
    />
  </div>
</template>

<script>
const API_BASE = '/api'

export default {
  name: 'App',
  data() {
    return {
      isRecording: false,
      isProcessing: false,
      isPlaying: false,
      status: 'idle', // idle | recording | processing | playing | error
      errorMessage: '',
      result: { text: '', reply_text: '', steps: [] },
      audioUrl: null,
      mediaRecorder: null,
      audioChunks: [],
    }
  },
  computed: {
    statusClass() {
      return this.status
    },
    statusText() {
      if (this.status === 'idle') return '点击下方按钮开始录音，说完后再次点击停止并发送。'
      if (this.status === 'recording') return '正在录音…'
      if (this.status === 'processing') return '识别中 / 思考中…'
      if (this.status === 'playing') return '正在播放回复。'
      if (this.status === 'error') return this.errorMessage || '出错了'
      return ''
    },
  },
  beforeUnmount() {
    this.stopRecording()
    if (this.audioUrl) URL.revokeObjectURL(this.audioUrl)
  },
  methods: {
    async toggleRecord() {
      if (this.isRecording) {
        this.stopRecording()
        return
      }
      this.startRecording()
    },
    async startRecording() {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
        const options = { mimeType: 'audio/webm;codecs=opus', audioBitsPerSecond: 128000 }
        if (!MediaRecorder.isTypeSupported(options.mimeType)) {
          options.mimeType = 'audio/webm'
        }
        if (!MediaRecorder.isTypeSupported(options.mimeType)) {
          options.mimeType = ''
        }
        this.mediaRecorder = new MediaRecorder(stream)
        this.audioChunks = []
        this.mediaRecorder.ondataavailable = (e) => {
          if (e.data.size) this.audioChunks.push(e.data)
        }
        this.mediaRecorder.onstop = () => {
          stream.getTracks().forEach((t) => t.stop())
          this.sendAudio()
        }
        this.mediaRecorder.start()
        this.isRecording = true
        this.status = 'recording'
        this.errorMessage = ''
      } catch (e) {
        this.status = 'error'
        this.errorMessage = '无法获取麦克风：' + (e.message || String(e))
      }
    },
    stopRecording() {
      if (!this.mediaRecorder || this.mediaRecorder.state === 'inactive') return
      this.mediaRecorder.stop()
      this.isRecording = false
    },
    async sendAudio() {
      if (!this.audioChunks.length) {
        this.status = 'idle'
        return
      }
      this.status = 'processing'
      this.isProcessing = true
      this.result = { text: '', reply_text: '', steps: [] }
      if (this.audioUrl) {
        URL.revokeObjectURL(this.audioUrl)
        this.audioUrl = null
      }
      const blob = new Blob(this.audioChunks, { type: 'audio/webm' })
      const form = new FormData()
      form.append('audio', blob, 'recording.webm')
      try {
        const res = await fetch(API_BASE + '/voice', {
          method: 'POST',
          body: form,
        })
        if (!res.ok) {
          const err = await res.json().catch(() => ({}))
          throw new Error(err.detail || res.statusText || '请求失败')
        }
        const data = await res.json()
        this.result = {
          text: data.text || '',
          reply_text: data.reply_text || '',
          steps: data.steps || [],
        }
        if (data.audio_base64) {
          const binary = atob(data.audio_base64)
          const pcmBytes = new Uint8Array(binary.length)
          for (let i = 0; i < binary.length; i++) pcmBytes[i] = binary.charCodeAt(i)
          const wavBlob = this.pcmToWav(pcmBytes, 16000, 1, 16)
          this.audioUrl = URL.createObjectURL(wavBlob)
          this.status = 'playing'
          this.$nextTick(() => {
            const el = this.$refs.audioEl
            if (el) {
              el.play().catch(() => {})
            }
          })
        } else {
          this.status = 'idle'
        }
      } catch (e) {
        this.status = 'error'
        this.errorMessage = e.message || String(e)
      } finally {
        this.isProcessing = false
      }
    },
    onPlayEnded() {
      this.status = 'idle'
    },
    pcmToWav(pcm, sampleRate, numChannels, bitsPerSample) {
      const bytesPerSample = bitsPerSample / 8
      const blockAlign = numChannels * bytesPerSample
      const dataSize = pcm.length
      const header = new ArrayBuffer(44)
      const view = new DataView(header)
      const writeStr = (offset, str) => {
        for (let i = 0; i < str.length; i++) view.setUint8(offset + i, str.charCodeAt(i))
      }
      writeStr(0, 'RIFF')
      view.setUint32(4, 36 + dataSize, true)
      writeStr(8, 'WAVE')
      writeStr(12, 'fmt ')
      view.setUint32(16, 16, true)
      view.setUint16(20, 1, true)
      view.setUint16(22, numChannels, true)
      view.setUint32(24, sampleRate, true)
      view.setUint32(28, sampleRate * blockAlign, true)
      view.setUint16(32, blockAlign, true)
      view.setUint16(34, bitsPerSample, true)
      writeStr(36, 'data')
      view.setUint32(40, dataSize, true)
      return new Blob([header, pcm], { type: 'audio/wav' })
    },
  },
}
</script>
