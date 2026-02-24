<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
import Button from 'primevue/button'
import config from "@/config";

const modelName = ref('')
const isVisionStarted = ref(false)
const streamImages = ref([])
const cam2Image = ref(null)
const cameralist = ref({})
let ws
let modelNameTimeout = null

const videoSrc = (camera_id) => `${config.API_URL}/api/config/cameras/${camera_id}/stream`
const cam2Src = 'http://localhost:8002/stream'

const get_camera_list = async () => {
    const res = await fetch(`${config.API_URL}/api/config/cameras`)
    cameralist.value = await res.json()
}

const toggleVision = () => {
    isVisionStarted.value = !isVisionStarted.value
    if (!isVisionStarted.value) {
        // Clear modelName after 10 seconds when manually stopped
        if (modelNameTimeout) clearTimeout(modelNameTimeout)
        modelNameTimeout = setTimeout(() => {
            modelName.value = ''
        }, 10000)
    }
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ action: isVisionStarted.value }))
}

onMounted(() => {
    get_camera_list()
    ws = new WebSocket(`${config.API_URL}/ws`)
    ws.onmessage = e => {
        const data = JSON.parse(e.data)

        if (typeof data.status === 'boolean') {
            isVisionStarted.value = data.status
            if (!data.status) {
                // Clear modelName after 10 seconds when stopped via WebSocket
                if (modelNameTimeout) clearTimeout(modelNameTimeout)
                modelNameTimeout = setTimeout(() => {
                    modelName.value = ''
                }, 10000)
            } else {
                // Clear any pending timeout when vision is started
                if (modelNameTimeout) {
                    clearTimeout(modelNameTimeout)
                    modelNameTimeout = null
                }
            }
        }

        if (data.classification) {
            modelName.value = data.classification.class
        }
    }

    ws.onerror = (err) => console.error('WebSocket error', err)
})

onBeforeUnmount(() => {
    // Kill MJPEG streams BEFORE DOM element is removed
    const el = streamImages.value
    if (Array.isArray(el)) {
        el.forEach(img => { if (img) img.src = '' })
    } else if (el) {
        el.src = ''
    }
    if (cam2Image.value) cam2Image.value.src = ''
    if (ws) ws.close()
    if (modelNameTimeout) clearTimeout(modelNameTimeout)
})
</script>

<template>
    <div class="relative w-full h-full bg-black flex items-center justify-center overflow-hidden">
        <div class="w-full h-full p-4 flex gap-2">
            <!-- Cam1 stream (main app) -->
            <div class="flex-1 relative">
                <div class="absolute top-2 left-2 z-10 px-2 py-1 rounded bg-black/60 text-white text-xs font-mono">CAM 1
                </div>
                <img v-if="cameralist && cameralist.length > 0" :src="videoSrc(cameralist[0].camera_id)"
                    ref="streamImages"
                    class="w-full h-full object-contain rounded-lg border border-white/10 shadow-lg bg-neutral-900" />
            </div>
            <!-- Cam2 stream (standalone app) -->
            <div v-if="cam2Src" class="flex-1 relative">
                <div class="absolute top-2 left-2 z-10 px-2 py-1 rounded bg-black/60 text-white text-xs font-mono">CAM 2
                </div>
                <img :src="cam2Src" ref="cam2Image"
                    class="w-full h-full object-contain rounded-lg border border-white/10 shadow-lg bg-neutral-900" />
            </div>
        </div>

        <div
            class="absolute top-4 left-1/2 -translate-x-1/2 px-5 py-2 rounded-2xl backdrop-blur-md bg-white/10 border border-white/20 shadow-md flex items-center gap-3 font-mono text-white font-semibold">
            <span :class="isVisionStarted ? 'bg-green-400 animate-pulse' : 'bg-red-400'"
                class="w-3 h-3 rounded-full inline-block"></span>
            <i :class="['pi', isVisionStarted ? 'pi-eye' : 'pi-eye-slash']"></i>
            <span class="ml-1">Model: {{ modelName || '—' }}</span>
            <span class="ml-3 text-sm text-white/70">|</span>
            <span class="ml-3 text-sm text-white/70">{{ isVisionStarted ? 'Running' : 'Stopped' }}</span>
        </div>

        <div class="absolute bottom-6 right-6">
            <Button :label="isVisionStarted ? 'Stop Vision' : 'Start Vision'"
                :icon="isVisionStarted ? 'pi pi-stop' : 'pi pi-play'" class="p-button-rounded p-button-lg invisible"
                :severity="isVisionStarted ? 'danger' : 'success'" @click="toggleVision" />
        </div>
    </div>
</template>

<style scoped>
.p-button-rounded {
    backdrop-filter: blur(6px);
    background-color: rgba(255, 255, 255, 0.10) !important;
    border: 1px solid rgba(255, 255, 255, 0.12) !important;
    color: white !important;
}

.p-button-rounded:hover {
    background-color: rgba(255, 255, 255, 0.16) !important;
}
</style>
