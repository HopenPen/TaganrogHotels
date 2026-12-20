<script setup>
import { computed, ref, watch } from 'vue'
import SearchForm from './SearchForm.vue'
import { catalog, session } from './store.js'
import { request } from './api.js'

const emit = defineEmits(['toggle-hotel'])
const onlyDifferences = ref(false)
const mobileId = ref(session.selected[0])
const result = ref(null)
const error = ref('')
const loading = ref(false)
let lastRequest = 0
const hotels = computed(() => session.selected.map(id => catalog.hotels.find(h => h.id === id)).filter(Boolean))
const priorities = [{ id: 'price', name: 'Низкая цена' }, { id: 'parking', name: 'Парковка' }, { id: 'cancel', name: 'Бесплатная отмена' }, { id: 'distance', name: 'Близость к ориентиру' }]
const money = value => new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB', maximumFractionDigits: 0 }).format(value)
const yesNo = value => value == null ? 'Нет данных' : value ? 'Есть' : 'Нет'
const rooms = hotel => hotel.rooms.filter(room => !room.archived && room.capacity >= session.trip.guests)
const chosenRoom = hotel => rooms(hotel).find(room => room.id === (session.choices[hotel.id] || offer(hotel)?.offerId)) || rooms(hotel)[0]
const offer = hotel => result.value?.offers?.find(item => item.hotelId === hotel.id)

// Здесь только отображение значений. Доступность, итоговые цены и пояснения возвращает сервер.
const rows = computed(() => result.value?.rows || [
  { title: 'Цена за ночь', values: Object.fromEntries(hotels.value.map(h => [h.id, chosenRoom(h) ? money(chosenRoom(h).price) : 'Нет подходящего номера'])) },
  { title: 'Парковка', values: Object.fromEntries(hotels.value.map(h => [h.id, yesNo(h.parking)])) },
  { title: 'Wi-Fi', values: Object.fromEntries(hotels.value.map(h => [h.id, yesNo(h.wifi)])) },
  { title: 'Особенность', values: Object.fromEntries(hotels.value.map(h => [h.id, h.feature || 'Нет данных'])) },
])
const visibleRows = computed(() => rows.value.filter(row => !onlyDifferences.value || new Set(hotels.value.map(h => row.values[h.id])).size > 1))

async function loadComparison() {
  const id = ++lastRequest
  result.value = null
  error.value = ''
  loading.value = false
  if (hotels.value.length < 2) return
  if (!session.trip.checkIn || !session.trip.checkOut) { error.value = 'Укажите даты поездки для расчёта сравнения.'; return }
  loading.value = true
  try {
    const data = await request('/comparison', 'POST', { hotelIds: session.selected, trip: session.trip, choices: session.choices, priorities: session.priorities, landmark: session.landmark })
    if (id === lastRequest) result.value = data
  } catch (failure) { if (id === lastRequest) error.value = failure.message }
  finally { if (id === lastRequest) loading.value = false }
}
watch(() => [session.selected, session.trip, session.choices, session.priorities, session.landmark, catalog.hotels], () => {
  if (!session.selected.includes(mobileId.value)) mobileId.value = session.selected[0]
  loadComparison()
}, { deep: true, immediate: true })
</script>

<template>
  <section class="page-intro"><p class="eyebrow">Выбор с понятными условиями</p><h1>Сравнение гостиниц</h1><p class="muted">Общие даты, гости и критерии для всех вариантов.</p></section>
  <SearchForm />
  <div v-if="hotels.length < 2" class="panel empty"><h2>Добавьте ещё гостиницу</h2><p>Для сравнения нужно от двух до пяти гостиниц.</p><a class="button" href="#catalog">Перейти в каталог</a></div>
  <template v-else>
    <section class="panel compare-settings">
      <label>Ориентир<select v-model="session.landmark"><option v-for="point in catalog.landmarks" :key="point.id" :value="point.id">{{ point.name }}</option></select></label>
      <fieldset><legend>Для меня важно</legend><div class="check-row"><label v-for="item in priorities" :key="item.id" class="check"><input v-model="session.priorities" type="checkbox" :value="item.id" />{{ item.name }}</label></div></fieldset>
      <label class="check"><input v-model="onlyDifferences" type="checkbox" />Только различия</label>
    </section>
    <p v-if="loading" role="status">Сервер рассчитывает сравнение…</p>
    <p v-if="error" class="error-text" role="alert">{{ error }} <button class="text-button" @click="loadComparison">Повторить</button></p>
    <p v-if="!result" class="small muted">Показаны характеристики каталога. Доступность, стоимость за весь срок, расстояние и пояснения появятся после ответа сервера.</p>
    <div class="mobile-tabs" role="group" aria-label="Показать гостиницу"><button v-for="hotel in hotels" :key="hotel.id" :class="{ secondary: mobileId !== hotel.id }" :aria-pressed="mobileId === hotel.id" @click="mobileId = hotel.id">{{ hotel.name }}</button></div>
    <div class="comparison-wrap">
      <table class="comparison-table" :style="{ '--hotels': hotels.length }">
        <caption class="sr-only">Сравнение характеристик выбранных гостиниц</caption>
        <thead><tr><th scope="col">Условия проживания</th><th v-for="hotel in hotels" :key="hotel.id" scope="col" :class="{ 'mobile-hidden': hotel.id !== mobileId }">
          <div class="section-line"><h2>{{ hotel.name }}</h2><button class="text-button" :aria-label="`Убрать ${hotel.name}`" @click="emit('toggle-hotel', hotel.id)">Убрать</button></div>
          <p class="small muted">{{ hotel.address }}</p>
          <label v-if="chosenRoom(hotel)">Номер и тариф<select :value="chosenRoom(hotel).id" :aria-label="`Номер в гостинице ${hotel.name}`" @change="session.choices[hotel.id] = $event.target.value"><option v-for="room in rooms(hotel)" :key="room.id" :value="room.id">{{ room.name }} · {{ room.tariff }}</option></select></label>
          <p v-else>Нет номера нужной вместимости</p>
          <p v-if="offer(hotel)?.available === false" class="error-text">{{ offer(hotel).reason || 'Нет доступного предложения' }}</p>
        </th></tr></thead>
        <tbody>
          <tr v-for="row in visibleRows" :key="row.title"><th scope="row">{{ row.title }}</th><td v-for="hotel in hotels" :key="hotel.id" :class="{ 'mobile-hidden': hotel.id !== mobileId }">{{ row.values[hotel.id] ?? 'Нет данных' }}</td></tr>
          <tr v-if="!visibleRows.length"><td :colspan="hotels.length + 1">Все показанные характеристики совпадают.</td></tr>
          <tr><th scope="row">Выбор номера</th><td v-for="hotel in hotels" :key="hotel.id" :class="{ 'mobile-hidden': hotel.id !== mobileId }"><a v-if="chosenRoom(hotel) && offer(hotel)?.available !== false" class="button" :href="`#book/${chosenRoom(hotel).id}`">Выбрать номер</a><span v-else class="muted">Нет предложения</span></td></tr>
        </tbody>
      </table>
    </div>
    <p v-if="result" class="small muted">Расчёт: {{ result.calculatedAt }} · Правила: версия {{ result.ruleVersion }}. Расстояния в ответе сервера указываются по прямой.</p>
    <div v-if="result?.explanations" class="explanation-grid"><article v-for="hotel in hotels" :key="hotel.id" class="panel" :class="{ 'mobile-hidden': hotel.id !== mobileId }"><h3>{{ hotel.name }}</h3><ul class="explanations"><li v-for="text in result.explanations[hotel.id]" :key="text">{{ text }}</li></ul></article></div>
  </template>
</template>
