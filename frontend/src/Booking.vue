<script setup>
import { computed, reactive, ref, watch, onMounted } from 'vue'
import SearchForm from './SearchForm.vue'
import PaymentPanel from './PaymentPanel.vue'
import { catalog, session } from './store.js'
import { request } from './api.js'

const props = defineProps({ roomId: String })
const hotel = computed(() => catalog.hotels.find(h => h.rooms.some(r => r.id === props.roomId)))
const room = computed(() => hotel.value?.rooms.find(r => r.id === props.roomId))
const contact = reactive({ name: session.user?.name || '', email: session.user?.email || '', phone: session.user?.phone || '' })
const quote = ref(null)
const booking = ref(null)
const confirmed = ref(false)
const error = ref('')
const busy = ref(false)
let requestId = null
let quoteRequest = 0
const money = value => new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB', maximumFractionDigits: 0 }).format(value)
const day = value => value ? new Date(`${value}T12:00:00`).toLocaleDateString('ru-RU') : 'Не выбрано'
watch(() => [session.trip, props.roomId], () => { quoteRequest++; quote.value = null; confirmed.value = false; error.value = ''; busy.value = false }, { deep: true })
onMounted(async () => {
  if (hotel.value && !catalog.demo) return
  try {
    const data = await request(`/rooms/${encodeURIComponent(props.roomId)}`)
    const index = catalog.hotels.findIndex(h => h.id === data.hotel.id)
    if (index === -1) catalog.hotels.push(data.hotel)
    else catalog.hotels[index] = data.hotel
  } catch (failure) { error.value = failure.message }
})
function openAccount() { location.hash = 'account' }
async function checkConditions() {
  const id = ++quoteRequest
  quote.value = null; confirmed.value = false; error.value = ''
  if (!session.trip.checkIn || !session.trip.checkOut) { error.value = 'Сначала укажите даты поездки.'; return }
  busy.value = true
  try {
    const data = await request('/bookings/quote', 'POST', { roomId: props.roomId, trip: session.trip })
    if (id === quoteRequest) { quote.value = data; requestId = crypto.randomUUID() }
  } catch (failure) { if (id === quoteRequest) error.value = failure.message }
  finally { if (id === quoteRequest) busy.value = false }
}
async function submit() {
  if (!quote.value || !confirmed.value || busy.value) return
  busy.value = true; error.value = ''
  try {
    const q = quote.value
    booking.value = await request('/bookings', 'POST', { requestId, roomId: q.roomId, tariffId: q.tariffId,
      trip: q.trip, acceptedPrice: q.total, acceptedTerms: q.terms, acceptedMealPlan: q.mealPlan,
      acceptedCancelHours: q.cancelHours, contact })
  } catch (failure) {
    error.value = failure.message
    if (failure.status === 409) { quote.value = null; confirmed.value = false }
  }
  finally { busy.value = false }
}
</script>

<template>
  <section class="page-intro"><a href="#catalog">Каталог гостиниц</a><h1>Оформление бронирования</h1><p class="muted">Проверьте условия и контактные данные перед подтверждением.</p></section>
  <p v-if="error" class="error-text" role="alert">{{ error }}</p>
  <div v-if="booking" class="panel confirmation"><h2>Бронь {{ booking.id }} создана</h2><p>Номер удерживается до {{ new Date(booking.expiresAt).toLocaleString('ru-RU', { timeZone: 'Europe/Moscow' }) }} (Москва). Для подтверждения брони завершите оплату до истечения удержания.</p><PaymentPanel :booking-id="booking.id" :status="booking.status" @changed="openAccount" /><a class="button" href="#account">Мои бронирования</a></div>
  <div v-else-if="!room || hotel.archived" class="panel empty"><h2>Номер не найден</h2><a href="#catalog">Выбрать другой номер</a></div>
  <template v-else>
    <SearchForm />
    <div class="booking-layout">
      <form v-if="session.user?.role === 'client'" class="panel" @submit.prevent="submit">
        <h2>Контактные данные</h2>
        <label>Имя и фамилия<input v-model.trim="contact.name" autocomplete="name" required maxlength="100" /></label>
        <label>Электронная почта<input v-model.trim="contact.email" type="email" autocomplete="email" required /></label>
        <label>Телефон<input v-model.trim="contact.phone" type="tel" autocomplete="tel" required /></label>
        <button type="button" class="secondary" :disabled="busy" @click="checkConditions">Проверить актуальные условия</button>
        <template v-if="quote"><p>Итого: <strong>{{ money(quote.total) }}</strong></p><p>{{ quote.conditions }}</p><label class="check"><input v-model="confirmed" type="checkbox" required />Подтверждаю цену и условия, полученные от сервера</label></template>
        <button type="submit" :disabled="!confirmed || !quote || busy">{{ busy ? 'Подождите…' : 'Создать бронирование' }}</button>
      </form>
      <section v-else class="panel"><h2>Для бронирования нужен вход клиентом</h2><p>Выбранный номер и параметры поездки сохранятся при переходе ко входу.</p><a class="button" href="#account" @click="session.pendingRoom = roomId">Войти или зарегистрироваться</a></section>
      <aside class="panel booking-summary"><img :src="hotel.image" alt="Иллюстрация гостиницы" /><h2>{{ hotel.name }}</h2><p class="muted">{{ hotel.address }}</p><h3>{{ room.name }} · {{ room.area }} м²</h3><p>{{ room.bed }} · до {{ room.capacity }} гостей</p><dl class="summary-list"><dt>Заезд</dt><dd>{{ day(session.trip.checkIn) }}</dd><dt>Выезд</dt><dd>{{ day(session.trip.checkOut) }}</dd><dt>Гости</dt><dd>{{ session.trip.guests }}</dd><dt>Тариф</dt><dd>{{ room.tariff }}</dd><dt>Питание</dt><dd>{{ room.mealPlan }}</dd><dt>Отмена</dt><dd>За {{ room.cancelHours }} ч до дня заезда (Москва)</dd></dl><p>Цена в каталоге: {{ money(room.price) }} / ночь</p><p class="small muted">Доступность, итоговую стоимость и актуальные условия возвращает сервер.</p></aside>
    </div>
  </template>
</template>
