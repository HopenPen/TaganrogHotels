<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { session } from './store.js'
import { request } from './api.js'
import PaymentPanel from './PaymentPanel.vue'
import OccupancyReport from './OccupancyReport.vue'

const tab = ref('bookings')
const hotels = ref([])
const hotelId = ref(null)
const hotel = computed(() => hotels.value.find(h => h.id === hotelId.value))
const staffAccess = computed(() => ['staff', 'admin'].includes(session.user?.role))
const isAdmin = computed(() => session.user?.role === 'admin')
const tabs = computed(() => [{ id: 'bookings', name: 'Бронирования' }, { id: 'catalog', name: 'Гостиница и номера' }, { id: 'closures', name: 'Закрытия' }, { id: 'report', name: 'Загрузка' }, ...(isAdmin.value ? [{ id: 'admin', name: 'Сеть и доступ' }] : [])])
const hotelDraft = ref(null)
const roomDraft = ref(null)
const bookings = ref([])
const closures = ref([])
const bookingFilter = ref('')
const telephone = ref(false)
const phoneRoom = ref('')
const phoneQuote = ref(null)
const phoneConfirmed = ref(false)
let phoneRequestId = null
const phoneTrip = reactive({ ...session.trip })
const contact = reactive({ name: '', email: '', phone: '' })
const closure = reactive({ roomId: '', checkIn: '', checkOut: '', reason: 'Ремонт' })
const newHotel = reactive({ name: '', address: '' })
const point = reactive({ name: '', lat: 47.21, lon: 38.93 })
const admin = reactive({ users: [], rules: {}, log: [], backups: [] })
const error = ref('')
const success = ref('')
const busy = ref(false)
const statuses = { pending: 'Временное удержание', confirmed: 'Подтверждена', checked_in: 'Гость заселён', checked_out: 'Проживание завершено', cancelled: 'Отменена', expired: 'Удержание истекло', paid_conflict: 'Конфликт оплаты' }
const filteredBookings = computed(() => bookings.value.filter(b => !bookingFilter.value || b.status === bookingFilter.value))
const money = value => new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB', maximumFractionDigits: 0 }).format(value)
const day = value => new Date(`${value}T12:00:00`).toLocaleDateString('ru-RU')
const path = suffix => `/staff/hotels/${hotelId.value}${suffix}`

async function loadHotels() {
  hotels.value = await request('/staff/hotels')
  if (!hotels.value.some(h => h.id === hotelId.value)) hotelId.value = hotels.value[0]?.id ?? null
}
async function loadHotelData() {
  bookings.value = []; closures.value = []
  if (!hotelId.value) return
  const id = hotelId.value
  try {
    const data = await Promise.all([request(path('/bookings')), request(path('/closures'))])
    if (id === hotelId.value) [bookings.value, closures.value] = data
  } catch (failure) { error.value = failure.message }
}
async function loadAdmin() {
  if (!isAdmin.value) return
  const [users, rules, log, backups] = await Promise.all(['/admin/users', '/admin/rules', '/admin/logs', '/admin/backups'].map(url => request(url)))
  Object.assign(admin, { users, rules, log, backups })
}
// Все изменения выполняются сервером; после успеха перечитываются его данные.
async function save(url, method = 'POST', data) {
  busy.value = true; error.value = ''; success.value = ''
  try {
    await request(url, method, data)
    await loadHotels()
    await loadHotelData()
    if (tab.value === 'admin') await loadAdmin()
    success.value = 'Операция выполнена сервером.'
  } catch (failure) { error.value = failure.message }
  finally { busy.value = false }
}
watch(staffAccess, async allowed => {
  if (!allowed) { hotels.value = []; return }
  try { await loadHotels() } catch (failure) { error.value = failure.message }
}, { immediate: true })
watch(hotelId, loadHotelData)
watch(hotel, value => {
  hotelDraft.value = value ? { ...value } : null
  roomDraft.value = null
  phoneRoom.value = value?.rooms[0]?.id || ''
  closure.roomId = phoneRoom.value
}, { immediate: true })
watch(tab, async value => {
  error.value = ''; success.value = ''
  if (value === 'admin') try { await loadAdmin() } catch (failure) { error.value = failure.message }
})
function editRoom(room) {
  roomDraft.value = room ? { ...room } : { name: '', category: 'Стандарт', capacity: 2, area: 20, price: 3000, tariff: 'Гибкий', breakfast: false, cancel: true, cancelHours: 24, terms: 'Полная предоплата; бесплатная отмена согласно сроку тарифа', bed: 'Двуспальная кровать', equipment: '', image: '/hotel.svg', plan: null }
}
function saveHotel() {
  const fields = Object.fromEntries(['name', 'address', 'description', 'feature', 'phone', 'email', 'lat', 'lon', 'parking', 'wifi', 'image'].map(key => [key, hotelDraft.value[key]]))
  save(path(''), 'PATCH', fields)
}
function saveRoom() {
  const id = roomDraft.value.id
  const fields = Object.fromEntries(['name', 'category', 'capacity', 'area', 'price', 'tariff', 'breakfast', 'cancel', 'cancelHours', 'terms', 'bed', 'equipment', 'image', 'plan', 'availableFrom', 'availableTo'].filter(key => roomDraft.value[key] !== undefined).map(key => [key, roomDraft.value[key]]))
  for (const key of ['availableFrom', 'availableTo']) if (fields[key] === '') fields[key] = null
  save(path(id ? `/rooms/${encodeURIComponent(id)}` : '/rooms'), id ? 'PATCH' : 'POST', fields)
}
watch(() => [phoneRoom.value, phoneTrip], () => { phoneQuote.value = null; phoneConfirmed.value = false }, { deep: true })
async function quotePhone() {
  error.value = ''; busy.value = true; phoneQuote.value = null; phoneConfirmed.value = false
  try {
    const room = hotel.value.rooms.find(r => r.id === phoneRoom.value)
    phoneQuote.value = await request('/bookings/quote', 'POST', { roomId: `${room.roomId}:${room.tariffId}`, trip: phoneTrip })
    phoneRequestId = crypto.randomUUID()
  } catch (failure) { error.value = failure.message }
  finally { busy.value = false }
}
async function createPhone() {
  if (!phoneQuote.value || !phoneConfirmed.value) return
  const q = phoneQuote.value
  busy.value = true; error.value = ''
  try {
    await request(path('/bookings'), 'POST', { requestId: phoneRequestId, roomId: q.roomId, tariffId: q.tariffId,
      trip: q.trip, acceptedPrice: q.total, acceptedTerms: q.terms, acceptedMealPlan: q.mealPlan,
      acceptedCancelHours: q.cancelHours, contact: { ...contact, email: contact.email || null } })
    phoneQuote.value = null; phoneConfirmed.value = false; telephone.value = false
    await loadHotelData()
    success.value = 'Телефонная бронь создана. Удержание действует 15 минут. Создайте ссылку на оплату в карточке бронирования.'
  } catch (failure) { error.value = failure.message; if (failure.status === 409) phoneQuote.value = null }
  finally { busy.value = false }
}
</script>

<template>
  <section class="page-intro"><p class="eyebrow">Рабочее место</p><h1>{{ isAdmin ? 'Управление сетью' : 'Управление гостиницей' }}</h1><p class="muted">Номерной фонд, бронирования и загрузка.</p></section>
  <div v-if="!staffAccess" class="panel empty"><h2>Нужен служебный доступ</h2><p>Войдите под учётной записью сотрудника или администратора.</p><a href="#account" class="button">Перейти ко входу</a></div>
  <template v-else>
    <p v-if="error" class="error-text" role="alert">{{ error }}</p><p v-if="success" role="status">{{ success }}</p>
    <div class="staff-toolbar"><label>Гостиница<select v-model="hotelId"><option v-for="h in hotels" :key="h.id" :value="h.id">{{ h.name }}{{ h.archived ? ' (архив)' : '' }}</option></select></label></div>
    <nav class="tabs staff-tabs" aria-label="Разделы управления"><button v-for="item in tabs" :key="item.id" :class="{ secondary: tab !== item.id }" :aria-pressed="tab === item.id" @click="tab = item.id">{{ item.name }}</button></nav>
    <section v-if="tab === 'admin' && isAdmin" class="management-grid">
      <div>
        <section class="panel"><h2>Гостиницы сети</h2><div v-for="h in hotels" :key="h.id" class="list-row"><span>{{ h.name }}{{ h.archived ? ' (архив)' : '' }}</span><button class="text-button" :disabled="busy" @click="save(`/admin/hotels/${h.id}`, 'PATCH', { archived: !h.archived })">{{ h.archived ? 'Вернуть' : 'В архив' }}</button></div><form @submit.prevent="save('/admin/hotels', 'POST', newHotel)"><h3>Новая гостиница</h3><label>Название<input v-model.trim="newHotel.name" required /></label><label>Адрес<input v-model.trim="newHotel.address" required /></label><button type="submit" :disabled="busy">Добавить гостиницу</button></form></section>
        <section class="panel"><h2>Сотрудники и роли</h2><div v-for="account in admin.users" :key="account.id" class="user-row"><strong>{{ account.name }}</strong><label>Роль<select :value="account.role" :disabled="busy || account.id === session.user.id" @change="save(`/admin/users/${account.id}`, 'PATCH', { role: $event.target.value })"><option value="client">Клиент</option><option value="staff">Сотрудник</option><option value="admin">Администратор</option></select></label><label v-if="account.role === 'staff'">Гостиницы<select multiple :value="account.hotelIds" :disabled="busy" @change="save(`/admin/users/${account.id}`, 'PATCH', { hotelIds: Array.from($event.target.selectedOptions, option => Number(option.value)) })"><option v-for="h in hotels" :key="h.id" :value="h.id">{{ h.name }}</option></select></label></div></section>
      </div>
      <div>
        <section class="panel"><h2>Справочник и правила</h2><p>Версия правил: {{ admin.rules.version ?? 'Нет данных' }}</p><p>Сравниваются 2–5 гостиниц. Пояснения: {{ admin.rules.criteria?.join(', ') }}</p><button class="secondary" :disabled="busy" @click="save('/admin/rules', 'PATCH', { criteria: ['price', 'parking', 'cancel', 'distance'] })">Создать новую версию правил</button><form @submit.prevent="save('/admin/landmarks', 'POST', point)"><h3>Добавить ориентир</h3><label>Название<input v-model.trim="point.name" required /></label><div class="form-grid"><label>Широта<input v-model.number="point.lat" type="number" min="-90" max="90" step="any" required /></label><label>Долгота<input v-model.number="point.lon" type="number" min="-180" max="180" step="any" required /></label></div><button type="submit" :disabled="busy">Добавить ориентир</button></form></section>
        <section class="panel"><h2>Резервное копирование</h2><button class="secondary" :disabled="busy" @click="save('/admin/backups')">Создать копию</button><div v-for="copy in admin.backups" :key="copy.id" class="list-row"><span>{{ copy.id }} · {{ copy.status }}<small v-if="copy.restored_at"> · Восстановление проверено за {{ copy.restore_seconds }} с</small></span><button v-if="copy.status === 'succeeded'" class="text-button" :disabled="busy" @click="save(`/admin/backups/${copy.id}/verify`)">Проверить восстановление</button></div><p class="small muted">Требуются настройки PostgreSQL и каталога копий на сервере. После запуска обновите раздел, чтобы получить результат. Регламент настраивается отдельно.</p><button class="text-button" :disabled="busy" @click="loadAdmin">Обновить результаты</button></section>
        <section class="panel"><h2>Журнал изменений</h2><ul class="events"><li v-for="entry in admin.log" :key="entry.id"><span class="small muted">{{ entry.at }} · {{ entry.actor }}</span><br />{{ entry.action }}</li></ul></section>
      </div>
    </section>
    <OccupancyReport v-else-if="tab === 'report'" :hotel-id="hotelId" :is-admin="isAdmin" />
    <div v-else-if="!hotel" class="panel empty">Данные гостиниц пока не получены от сервера.</div>
    <template v-else>
      <section v-if="tab === 'bookings'">
        <div class="results-heading"><h2>Бронирования · {{ hotel.name }}</h2><div class="actions"><label class="sort-label">Статус<select v-model="bookingFilter"><option value="">Все</option><option v-for="(title, id) in statuses" :key="id" :value="id">{{ title }}</option></select></label><button @click="telephone = !telephone">Телефонная бронь</button></div></div>
        <form v-if="telephone" class="panel" @submit.prevent="createPhone"><h3>Новое обращение по телефону</h3><div class="form-grid"><label>Заезд<input v-model="phoneTrip.checkIn" type="date" required /></label><label>Выезд<input v-model="phoneTrip.checkOut" type="date" :min="phoneTrip.checkIn" required /></label><label>Гости<input v-model.number="phoneTrip.guests" type="number" min="1" max="8" required /></label><label>Номер<select v-model="phoneRoom" required><option v-for="r in hotel.rooms" :key="r.id" :value="r.id">{{ r.name }}</option></select></label><label>Имя и фамилия<input v-model.trim="contact.name" required /></label><label>Телефон<input v-model.trim="contact.phone" type="tel" required /></label><label>Почта<input v-model.trim="contact.email" type="email" /></label></div><button type="button" class="secondary" :disabled="busy" @click="quotePhone">Проверить цену и доступность</button><template v-if="phoneQuote"><p>Итого: {{ money(phoneQuote.total) }}. {{ phoneQuote.conditions }}</p><label class="check"><input v-model="phoneConfirmed" type="checkbox" required />Клиент подтвердил условия</label></template><button type="submit" :disabled="busy || !phoneQuote || !phoneConfirmed">Создать телефонную бронь</button></form>
        <div v-if="!filteredBookings.length" class="panel empty">Список бронирований пуст.</div>
        <article v-for="b in filteredBookings" :key="b.id" class="panel booking-card"><div class="section-line"><h3>{{ b.id }} · {{ b.roomName }}</h3><span class="status" :class="b.status">{{ statuses[b.status] || b.status }}</span></div><p>{{ b.contact.name }} · {{ b.contact.phone }} · {{ b.contact.email }}</p><p>{{ day(b.checkIn) }} — {{ day(b.checkOut) }} · {{ money(b.total) }}</p><div class="actions"><button v-if="b.status === 'confirmed'" :disabled="busy" @click="save(path(`/bookings/${b.id}/check-in`))">Заселить</button><button v-if="b.status === 'checked_in'" :disabled="busy" @click="save(path(`/bookings/${b.id}/check-out`))">Оформить выезд</button><button v-if="['pending', 'confirmed'].includes(b.status)" class="secondary" :disabled="busy" @click="save(path(`/bookings/${b.id}/cancel`))">Запросить отмену</button></div><PaymentPanel :booking-id="b.id" :status="b.status" share @changed="loadHotelData" /></article>
      </section>
      <section v-if="tab === 'catalog'" class="management-grid">
        <form class="panel" @submit.prevent="saveHotel"><h2>Сведения гостиницы</h2><label>Название<input v-model.trim="hotelDraft.name" required /></label><label>Адрес<input v-model.trim="hotelDraft.address" required /></label><label>Описание<textarea v-model.trim="hotelDraft.description" rows="3"></textarea></label><label>Особенность<input v-model.trim="hotelDraft.feature" /></label><div class="form-grid"><label>Широта<input v-model.number="hotelDraft.lat" type="number" step="any" min="-90" max="90" required /></label><label>Долгота<input v-model.number="hotelDraft.lon" type="number" step="any" min="-180" max="180" required /></label><label>Телефон<input v-model.trim="hotelDraft.phone" type="tel" /></label><label>Почта<input v-model.trim="hotelDraft.email" type="email" /></label><label>Парковка<select v-model="hotelDraft.parking"><option :value="true">Есть</option><option :value="false">Нет</option><option :value="null">Нет данных</option></select></label><label>Wi-Fi<select v-model="hotelDraft.wifi"><option :value="true">Есть</option><option :value="false">Нет</option><option :value="null">Нет данных</option></select></label></div><label>URL фото<input v-model.trim="hotelDraft.image" required /></label><button type="submit" :disabled="busy">Сохранить гостиницу</button></form>
        <div><section class="panel"><div class="section-line"><h2>Номера и тарифы</h2><button class="secondary" @click="editRoom(null)">Добавить номер</button></div><div v-for="r in hotel.rooms" :key="r.id" class="list-row"><div><strong>{{ r.name }}{{ r.archived ? ' (архив)' : '' }}</strong><p class="small muted">{{ money(r.price) }} / ночь · до {{ r.capacity }} гост.</p></div><div class="actions"><button class="text-button" @click="editRoom(r)">Изменить</button><button class="text-button" :disabled="busy" @click="save(path(`/rooms/${r.id}`), 'PATCH', { archived: !r.archived })">{{ r.archived ? 'Вернуть' : 'В архив' }}</button></div></div></section>
          <form v-if="roomDraft" class="panel" @submit.prevent="saveRoom"><h3>Номер и тариф</h3><div class="form-grid"><label>Название<input v-model.trim="roomDraft.name" required /></label><label>Категория<select v-model="roomDraft.category"><option>Стандарт</option><option>Семейный</option></select></label><label>Цена за ночь, ₽<input v-model.number="roomDraft.price" type="number" min="1" step="1" required /></label><label>Вместимость<input v-model.number="roomDraft.capacity" type="number" min="1" max="8" required /></label><label>Площадь, м²<input v-model.number="roomDraft.area" type="number" min="1" required /></label><label>Тариф<input v-model.trim="roomDraft.tariff" required /></label></div><label>Кровати<input v-model.trim="roomDraft.bed" required /></label><label>Оснащение<input v-model.trim="roomDraft.equipment" /></label><label>URL фото<input v-model.trim="roomDraft.image" /></label><label>URL планировки<input v-model.trim="roomDraft.plan" /></label><label class="check"><input v-model="roomDraft.breakfast" type="checkbox" />Завтрак включён</label><label>Бесплатная отмена: часов до дня заезда<input v-model.number="roomDraft.cancelHours" type="number" min="0" max="8760" required /></label><label>Условия<textarea v-model.trim="roomDraft.terms" required></textarea></label><label>Эксплуатация с<input v-model="roomDraft.availableFrom" type="date" /></label><label>Эксплуатация до (не включается)<input v-model="roomDraft.availableTo" type="date" /></label><div class="actions"><button type="submit" :disabled="busy">Сохранить номер</button><button type="button" class="secondary" @click="roomDraft = null">Закрыть</button></div></form>
        </div>
      </section>
      <section v-if="tab === 'closures'" class="management-grid"><form class="panel" @submit.prevent="save(path('/closures'), 'POST', closure)"><h2>Закрыть номер</h2><label>Номер<select v-model="closure.roomId" required><option v-for="r in hotel.rooms" :key="r.id" :value="r.id">{{ r.name }}</option></select></label><label>Начало<input v-model="closure.checkIn" type="date" required /></label><label>Окончание (не включается)<input v-model="closure.checkOut" type="date" :min="closure.checkIn" required /></label><label>Причина<input v-model.trim="closure.reason" required /></label><button type="submit" :disabled="busy">Добавить закрытие</button></form><div class="panel"><h2>Периоды закрытия</h2><div v-for="c in closures" :key="c.id" class="list-row"><span>{{ c.roomName }} · {{ day(c.checkIn) }} — {{ day(c.checkOut) }} · {{ c.reason }}</span><button class="text-button" :disabled="busy" @click="save(path(`/closures/${c.id}`), 'DELETE')">Снять</button></div></div></section>
    </template>
  </template>
</template>
