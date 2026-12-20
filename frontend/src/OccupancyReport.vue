<script setup>
import { computed, onUnmounted, reactive, ref, watch } from 'vue'
import { session } from './store.js'
import { request } from './api.js'

const props = defineProps({ hotelId: Number, isAdmin: Boolean })
const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Moscow' }).format(new Date())
const nextDay = new Date(`${today}T12:00:00Z`)
nextDay.setUTCDate(nextDay.getUTCDate() + 1)
const period = reactive({
  checkIn: session.trip.checkIn || `${today.slice(0, 7)}-01`,
  checkOut: session.trip.checkOut || nextDay.toISOString().slice(0, 10),
})
const wholeNetwork = ref(false)
const result = ref(null)
const error = ref('')
const loading = ref(false)
let requestNumber = 0
const network = computed(() => props.isAdmin && wholeNetwork.value)
const percent = value => value === null ? 'Нет фонда' : `${new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 2 }).format(value)}%`
const day = value => new Date(`${value}T12:00:00`).toLocaleDateString('ru-RU')
const calculatedTime = value => new Date(value).toLocaleString('ru-RU', { timeZone: 'Europe/Moscow' })

function invalidate() {
  requestNumber++
  result.value = null
  error.value = ''
  loading.value = false
}
watch(() => [period.checkIn, period.checkOut, network.value, props.hotelId, props.isAdmin], invalidate)
onUnmounted(invalidate)

async function load() {
  invalidate()
  if (!period.checkIn || !period.checkOut || period.checkOut <= period.checkIn) {
    error.value = 'Укажите период: окончание должно быть позже начала.'
    return
  }
  if (!network.value && !props.hotelId) {
    error.value = 'Выберите гостиницу для отчёта.'
    return
  }
  const id = requestNumber
  loading.value = true
  const query = new URLSearchParams(period)
  if (!network.value) query.set('hotelId', props.hotelId)
  try {
    const data = await request(`/staff/occupancy?${query}`)
    if (id === requestNumber) result.value = data
  } catch (failure) {
    if (id === requestNumber) error.value = failure.message
  } finally {
    if (id === requestNumber) loading.value = false
  }
}
</script>

<template>
  <section class="panel">
    <h2>Загрузка номерного фонда</h2>
    <p class="muted">Одна номеро-ночь — один номер на одну ночь. Загрузка = занятые / доступные номеро-ночи × 100%.</p>
    <form @submit.prevent="load">
      <div class="form-grid">
        <label>Начало периода<input v-model="period.checkIn" type="date" required /></label>
        <label>Окончание (не включается)<input v-model="period.checkOut" type="date" :min="period.checkIn" required /></label>
      </div>
      <label v-if="isAdmin" class="check"><input v-model="wholeNetwork" type="checkbox" />Вся сеть</label>
      <button type="submit" :disabled="loading">{{ loading ? 'Рассчитываем…' : 'Получить отчёт' }}</button>
    </form>
    <p v-if="error" class="error-text" role="alert">{{ error }}</p>
    <p v-if="loading" role="status">Формируется отчёт о загрузке.</p>
    <template v-if="result">
      <h3>{{ result.scope === 'network' ? 'Вся сеть' : result.hotels[0]?.hotel_name }} · {{ day(result.checkIn) }} — {{ day(result.checkOut) }}</h3>
      <div class="stats-grid">
        <div><strong>{{ percent(result.percent) }}</strong><span>Загрузка</span></div>
        <div><strong>{{ result.occupied }}</strong><span>Занятые номеро-ночи</span></div>
        <div><strong>{{ result.available }}</strong><span>Доступные номеро-ночи</span></div>
      </div>
      <p v-if="result.note" role="status">{{ result.note }}</p>
      <div v-if="result.hotels.length" class="occupancy-table-wrap" tabindex="0" aria-label="Загрузка по гостиницам, таблицу можно прокручивать">
        <table class="occupancy-table">
          <caption>Загрузка по гостиницам за {{ result.nights }} ноч.</caption>
          <thead><tr><th scope="col">Гостиница</th><th scope="col">Доступно</th><th scope="col">Занято</th><th scope="col">Загрузка</th></tr></thead>
          <tbody><tr v-for="item in result.hotels" :key="item.hotel_id">
            <th scope="row">{{ item.hotel_name }}<span v-if="item.archived" class="small muted"> · архив</span><small v-if="item.note" class="inventory-note">{{ item.note }}</small></th>
            <td>{{ item.available_nights }}</td><td>{{ item.booked_nights }}</td><td>{{ percent(item.occupancy_pct) }}</td>
          </tr></tbody>
        </table>
      </div>
      <p v-else class="muted">В сети пока нет гостиниц.</p>
      <p class="small muted">Рассчитано {{ calculatedTime(result.calculatedAt) }} (Москва). Общий процент рассчитан по сумме номеро-ночей, а не как среднее процентов гостиниц.</p>
    </template>
    <p class="small muted">Учитываются подтверждённые брони, заселения и завершённые проживания. Временные удержания, отмены и истёкшие брони исключены. Закрытия уменьшают доступный фонд. История архивных номеров сохраняется; фонд определяется датами эксплуатации.</p>
  </section>
</template>

<style scoped>
.occupancy-table-wrap { margin-top: 24px; overflow-x: auto; }
.occupancy-table { width: 100%; border-collapse: collapse; min-width: 500px; }
.occupancy-table caption { text-align: left; margin-bottom: 12px; font-weight: 600; }
.occupancy-table th, .occupancy-table td { padding: 12px; border-bottom: 1px solid #dce3eb; text-align: right; vertical-align: top; }
.occupancy-table th:first-child { text-align: left; }
.inventory-note { display: block; max-width: 32em; margin-top: 5px; font-weight: 400; }
</style>
