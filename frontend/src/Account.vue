<script setup>
import { reactive, ref, watch } from 'vue'
import { session } from './store.js'
import { request } from './api.js'

const registering = ref(false)
const form = reactive({ name: '', email: '', phone: '', password: '' })
const profile = reactive({ name: '', email: '', phone: '' })
const bookings = ref([])
const error = ref('')
const busy = ref(false)
const cancelling = ref(null)
const roles = { client: 'Клиент', staff: 'Сотрудник', admin: 'Администратор' }
const statuses = { pending: 'Ожидает оплаты', confirmed: 'Подтверждена', checkedIn: 'Гость заселён', completed: 'Проживание завершено', cancelled: 'Отменена', expired: 'Время оплаты истекло' }
const money = value => new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB', maximumFractionDigits: 0 }).format(value)
const day = value => new Date(`${value}T12:00:00`).toLocaleDateString('ru-RU')

async function loadBookings() {
  try { bookings.value = await request('/bookings') }
  catch (failure) { error.value = failure.message }
}
watch(() => session.user, account => {
  bookings.value = []
  if (!account) return
  Object.assign(profile, { name: account.name, email: account.email, phone: account.phone })
  if (account.role === 'client') loadBookings()
}, { immediate: true })
async function submit() {
  busy.value = true; error.value = ''
  try {
    session.user = await request(registering.value ? '/auth/register' : '/auth/login', 'POST', registering.value ? { ...form } : { email: form.email, password: form.password })
    form.password = ''
    if (session.pendingRoom && session.user.role === 'client') { const id = session.pendingRoom; session.pendingRoom = null; location.hash = `book/${id}` }
    else if (session.user.role !== 'client') location.hash = 'staff'
  } catch (failure) { error.value = failure.message }
  finally { busy.value = false }
}
async function saveProfile() {
  busy.value = true; error.value = ''
  try { session.user = await request('/auth/me', 'PATCH', profile) }
  catch (failure) { error.value = failure.message }
  finally { busy.value = false }
}
async function logout() {
  try { await request('/auth/logout', 'POST'); session.user = null; error.value = '' }
  catch (failure) { error.value = failure.message }
}
async function cancelBooking(id) {
  busy.value = true; error.value = ''
  try { await request(`/bookings/${encodeURIComponent(id)}/cancel`, 'POST'); cancelling.value = null; await loadBookings() }
  catch (failure) { error.value = failure.message }
  finally { busy.value = false }
}
async function payBooking(id) {
  busy.value = true; error.value = ''
  try {
    const data = await request(`/bookings/${encodeURIComponent(id)}/payment`, 'POST')
    if (!data?.url || !/^https?:\/\//.test(data.url)) throw new Error('Сервер не вернул адрес платёжной страницы.')
    location.href = data.url
  } catch (failure) { error.value = failure.message }
  finally { busy.value = false }
}
</script>

<template>
  <section class="page-intro"><p class="eyebrow">Ваша поездка под рукой</p><h1>{{ session.user ? 'Личный кабинет' : 'Вход в личный кабинет' }}</h1><p class="muted">Бронирования, их статусы и контактные данные в одном месте.</p></section>
  <p v-if="error" class="error-text" role="alert">{{ error }}</p>
  <div v-if="!session.user" class="auth-layout">
    <form class="panel" @submit.prevent="submit"><div class="tabs"><button type="button" :class="{ secondary: registering }" @click="registering = false; error = ''">Вход</button><button type="button" :class="{ secondary: !registering }" @click="registering = true; error = ''">Регистрация</button></div><label v-if="registering">Имя и фамилия<input v-model.trim="form.name" autocomplete="name" required maxlength="100" /></label><label>Электронная почта<input v-model.trim="form.email" type="email" autocomplete="username" required /></label><label v-if="registering">Телефон<input v-model.trim="form.phone" type="tel" autocomplete="tel" required /></label><label>Пароль<input v-model="form.password" type="password" :autocomplete="registering ? 'new-password' : 'current-password'" minlength="6" required /></label><button type="submit" :disabled="busy">{{ busy ? 'Подождите…' : registering ? 'Создать аккаунт' : 'Войти' }}</button></form>
    <aside class="panel"><h2>Ваши бронирования</h2><p>После входа здесь появятся бронирования и их текущие статусы.</p><p class="small muted">Вход, регистрация и сохранение данных требуют работающего FastAPI.</p></aside>
  </div>
  <template v-else>
    <div class="section-line account-heading"><p><strong>{{ session.user.name }}</strong> <span class="tag">{{ roles[session.user.role] }}</span></p><button class="secondary" @click="logout">Выйти</button></div>
    <div class="account-layout">
      <section><h2>Мои бронирования</h2><div v-if="session.user.role !== 'client'" class="panel"><a href="#staff">Открыть управление</a></div><div v-else-if="!bookings.length" class="panel empty"><p>{{ error ? 'Не удалось загрузить бронирования.' : 'Бронирований пока нет.' }}</p><button class="secondary" @click="loadBookings">Обновить</button></div>
        <article v-for="b in bookings" :key="b.id" class="panel booking-card"><div class="section-line"><span class="small muted">{{ b.id }}</span><span class="status" :class="b.status">{{ statuses[b.status] || b.status }}</span></div><h3>{{ b.hotelName }} · {{ b.roomName }}</h3><p>{{ day(b.checkIn) }} — {{ day(b.checkOut) }} · {{ b.guests }} гост.</p><p><strong>{{ money(b.total) }}</strong> · {{ b.tariff }}</p><p class="small">Платёж: {{ b.payment }} · Возврат: {{ b.refund }}</p><p v-if="b.status === 'pending'">Срок оплаты: {{ b.expiresAt }}</p><div class="actions"><button v-if="b.status === 'pending'" :disabled="busy" @click="payBooking(b.id)">Перейти к оплате</button><button v-if="['pending', 'confirmed'].includes(b.status)" class="secondary" :disabled="busy" @click="cancelling = b.id">Отменить бронь</button></div><div v-if="cancelling === b.id" class="inline-confirm"><p>Запросить отмену бронирования {{ b.id }}?</p><div class="actions"><button class="danger" :disabled="busy" @click="cancelBooking(b.id)">Да, отменить</button><button class="secondary" @click="cancelling = null">Оставить бронь</button></div></div><details><summary>История и уведомления</summary><ul class="events"><li v-for="(event, index) in b.events" :key="index">{{ event.text }}</li></ul></details></article>
      </section>
      <form class="panel profile-panel" @submit.prevent="saveProfile"><h2>Мои данные</h2><label>Имя и фамилия<input v-model.trim="profile.name" required autocomplete="name" /></label><label>Электронная почта<input v-model.trim="profile.email" type="email" required autocomplete="email" /></label><label>Телефон<input v-model.trim="profile.phone" type="tel" required autocomplete="tel" /></label><button class="secondary" type="submit" :disabled="busy">Сохранить данные</button></form>
    </div>
  </template>
</template>
