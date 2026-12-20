<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { request } from './api.js'

const props = defineProps({ bookingId: { type: [String, Number], required: true }, status: String, share: Boolean })
const emit = defineEmits(['changed'])
const state = ref(null)
const error = ref('')
const busy = ref(false)
let timer, generation = 0, requestId = null, disposed = false
const money = value => new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB' }).format(value)
const paymentLabels = { pending: 'Ожидается оплата', succeeded: 'Оплачено', failed: 'Оплата не прошла или отменена' }
const refundLabels = { pending: 'Возврат обрабатывается', succeeded: 'Возврат выполнен', failed: 'Возврат требует проверки сотрудником' }

function accept(data) {
  const previous = state.value
  state.value = data
  if (data.bookingStatus !== props.status || (previous && JSON.stringify(previous.refunds) !== JSON.stringify(data.refunds))) emit('changed')
}
function schedule() {
  clearTimeout(timer)
  if (!disposed && (state.value?.bookingStatus === 'pending' || state.value?.payment?.status === 'pending' || state.value?.refunds.some(r => r.status === 'pending'))) {
    timer = setTimeout(() => load(true), 15000)
  }
}
async function load(refresh = false) {
  if (busy.value) return
  const current = generation
  busy.value = true; error.value = ''
  try {
    const data = await request(`/payments/bookings/${encodeURIComponent(props.bookingId)}${refresh ? '/refresh' : ''}`, refresh ? 'POST' : 'GET')
    if (current === generation && !disposed) accept(data)
  } catch (failure) { if (current === generation && !disposed) error.value = failure.message }
  finally { if (current === generation && !disposed) { busy.value = false; schedule() } }
}
async function pay() {
  if (busy.value) return
  const current = generation
  busy.value = true; error.value = ''
  requestId ||= crypto.randomUUID()
  try {
    const data = await request(`/payments/bookings/${encodeURIComponent(props.bookingId)}/checkout`, 'POST', { requestId })
    if (current !== generation || disposed) return
    accept(data)
    if (data.payment?.status === 'failed') requestId = null
    if (data.payment?.confirmationUrl && !props.share) window.location.assign(data.payment.confirmationUrl)
  } catch (failure) { if (current === generation && !disposed) error.value = failure.message }
  finally { if (current === generation && !disposed) { busy.value = false; schedule() } }
}
watch(() => props.bookingId, () => {
  generation++; clearTimeout(timer); state.value = null; requestId = null; busy.value = false
  load(new URLSearchParams(location.search).has('payment_return'))
}, { immediate: true })
watch(() => props.status, () => load())
onBeforeUnmount(() => { disposed = true; generation++; clearTimeout(timer) })
</script>

<template>
  <div class="payment-panel">
    <p v-if="state?.testMode" class="small muted">Тестовая оплата ЮKassa. Используйте только тестовые карты: настоящие деньги не списываются.</p>
    <p v-if="state?.payment"><strong>{{ paymentLabels[state.payment.status] }}</strong> · {{ money(state.payment.amount) }}</p>
    <p v-if="state?.payment?.error" class="small error-text">{{ state.payment.error === 'creation_uncertain' ? 'Статус создания платежа требует проверки сотрудником. Повторная оплата заблокирована.' : 'Не удалось проверить платёж. Проверка будет повторена; при длительной ошибке обратитесь к сотруднику.' }}</p>
    <p v-for="refund in state?.refunds || []" :key="refund.id" class="small">{{ refundLabels[refund.status] }} · {{ money(refund.amount) }}<span v-if="refund.error">. Требуется проверка сервиса оплаты.</span></p>
    <p v-if="state && !state.enabled" class="small muted">Приём оплаты временно недоступен.</p>
    <div class="actions">
      <button v-if="state?.canPay && (!state.payment || state.payment.status === 'failed')" :disabled="busy" @click="pay">{{ busy ? 'Подождите…' : share ? 'Создать ссылку на оплату' : 'Оплатить в ЮKassa' }}</button>
      <button v-else-if="state?.canPay && state.payment?.status === 'pending' && !state.payment.confirmationUrl && !state.payment.error" :disabled="busy" @click="pay">Получить ссылку на оплату</button>
      <a v-if="state?.canPay && state.payment?.confirmationUrl" class="button" :href="state.payment.confirmationUrl" :target="share ? '_blank' : undefined" rel="noopener noreferrer">{{ share ? 'Открыть страницу оплаты' : 'Продолжить оплату' }}</a>
      <button class="secondary" :disabled="busy" @click="load(true)">Проверить статус оплаты</button>
    </div>
    <p v-if="share && state?.canPay && state.payment?.confirmationUrl" class="small"><label>Ссылка для гостя<input readonly :value="state.payment.confirmationUrl" @focus="$event.target.select()" /></label></p>
    <p v-if="error" class="error-text" role="alert">{{ error }}</p>
  </div>
</template>
