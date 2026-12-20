<script setup>
import { computed, reactive, ref, onMounted } from 'vue'
import SearchForm from './SearchForm.vue'
import { catalog, session } from './store.js'
import { request } from './api.js'

const emit = defineEmits(['toggle-hotel'])
const error = ref('')
const loading = ref(false)
const availableOffers = ref(null)
const money = value => new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB', maximumFractionDigits: 0 }).format(value)
const yesNo = value => value == null ? 'Нет данных' : value ? 'Есть' : 'Нет'
function toggleHotel(id) { emit('toggle-hotel', id) }
function go(page) { location.hash = page }
async function loadHotels() {
  loading.value = true
  error.value = ''
  try {
    const query = new URLSearchParams(session.trip)
    const [fullCatalog, available] = await Promise.all([request('/hotels'), request(`/hotels?${query}`)])
    const currentOffers = new Map(available.flatMap(h => h.rooms.map(r => [r.id, r])))
    catalog.hotels = fullCatalog.map(h => ({ ...h, rooms: h.rooms.map(r => ({ ...r, ...currentOffers.get(r.id) })) }))
    availableOffers.value = new Set(available.flatMap(h => h.rooms.map(r => r.id)))
    catalog.demo = false
  } catch (failure) { error.value = failure.message }
  finally { loading.value = false }
}
onMounted(loadHotels)
const filters = reactive({ name: '', max: '', category: '', parking: false, breakfast: false, cancel: false, sort: 'price' })
const opened = ref(null)
function rooms(hotel) {
  return hotel.rooms.filter(r => !r.archived && (!availableOffers.value || availableOffers.value.has(r.id)) && r.capacity >= session.trip.guests && (!filters.category || r.category === filters.category) && (!filters.max || r.price <= filters.max) && (!filters.breakfast || r.breakfast) && (!filters.cancel || r.cancel)).sort((a, b) => a.price - b.price)
}
const results = computed(() => {
  const hotels = catalog.hotels.filter(h => !h.archived && h.name.toLowerCase().includes(filters.name.toLowerCase()) && (!filters.parking || h.parking === true) && rooms(h).length)
  return hotels.sort((a, b) => filters.sort === 'name' ? a.name.localeCompare(b.name, 'ru') : rooms(a)[0].price - rooms(b)[0].price)
})
function reset() { Object.assign(filters, { name: '', max: '', category: '', parking: false, breakfast: false, cancel: false, sort: 'price' }) }
</script>

<template>
  <section class="page-intro"><p class="eyebrow">Отдых на берегу Азовского моря</p><h1>Гостиницы Таганрога</h1><p class="muted">Подберите номер, сравните условия и спланируйте свою поездку.</p></section>
  <SearchForm @search="loadHotels" />
  <p v-if="loading" role="status">Загрузка гостиниц…</p>
  <p v-if="error" class="error-text" role="alert">{{ error }} <button class="text-button" @click="loadHotels">Повторить</button></p>
  <p v-if="catalog.demo" class="small muted">Показаны статические примеры. Доступность и окончательную стоимость должен подтвердить сервер.</p>
  <div class="catalog-layout">
    <aside class="panel filters" aria-label="Фильтры гостиниц">
      <div class="section-line"><h2>Фильтры</h2><button class="text-button" @click="reset">Сбросить</button></div>
      <label>Название гостиницы<input v-model.trim="filters.name" type="search" placeholder="Например, Маяк" /></label>
      <label>Бюджет за ночь, ₽<input v-model.number="filters.max" type="number" min="0" placeholder="Без ограничений" /></label>
      <label>Категория<select v-model="filters.category"><option value="">Любая</option><option>Стандарт</option><option>Семейный</option></select></label>
      <fieldset><legend>Важные условия</legend><label class="check"><input v-model="filters.parking" type="checkbox" /> Парковка</label><label class="check"><input v-model="filters.breakfast" type="checkbox" /> Завтрак включён</label><label class="check"><input v-model="filters.cancel" type="checkbox" /> Бесплатная отмена</label></fieldset>
      <p class="small muted">Удобства с неизвестным значением не проходят фильтр.</p>
    </aside>
    <section>
      <div class="results-heading"><h2>Найдено гостиниц: {{ results.length }}</h2><label class="sort-label">Сначала<select v-model="filters.sort"><option value="price">Недорогие</option><option value="name">По названию</option></select></label></div>
      <div v-if="!results.length" class="panel empty"><h2>Подходящих номеров нет</h2><p>Измените даты, число гостей или условия поиска.</p><button class="secondary" @click="reset">Сбросить фильтры</button></div>
      <div class="hotel-grid">
        <article v-for="hotel in results" :key="hotel.id" class="hotel-card" :class="{ expanded: opened === hotel.id }">
          <div class="hotel-cover" :class="`cover-${hotel.id % 3}`"><img :src="hotel.image" :alt="`Иллюстрация гостиницы ${hotel.name}`" /><span class="image-label">Иллюстрация</span><span v-if="hotel.parking" class="cover-tag">Есть парковка</span></div>
          <div class="hotel-content">
            <h3>{{ hotel.name }}</h3><p class="address">Таганрог, {{ hotel.address }}</p><p class="hotel-description">{{ hotel.feature }}</p>
            <div class="amenities"><span>Wi-Fi: {{ yesNo(hotel.wifi).toLowerCase() }}</span><span>Парковка: {{ yesNo(hotel.parking).toLowerCase() }}</span><span>{{ rooms(hotel)[0].area == null ? 'Площадь: нет данных' : `${rooms(hotel)[0].area} м²` }}</span></div>
            <div class="price-line"><div><strong>{{ money(rooms(hotel)[0].price) }} / ночь</strong><p class="small muted">{{ session.trip.guests }} гост. · {{ rooms(hotel)[0].name }}</p></div></div>
            <p class="small">{{ rooms(hotel)[0].mealPlan }} · Бесплатная отмена за {{ rooms(hotel)[0].cancelHours }} ч до дня заезда</p>
            <div class="actions"><button class="secondary" @click="opened = opened === hotel.id ? null : hotel.id">{{ opened === hotel.id ? 'Скрыть' : 'Подробнее' }}</button><button :class="session.selected.includes(hotel.id) ? 'selected-button' : 'secondary'" :aria-pressed="session.selected.includes(hotel.id)" @click="toggleHotel(hotel.id)">{{ session.selected.includes(hotel.id) ? 'В сравнении ✓' : 'К сравнению' }}</button></div>
          </div>
          <div v-if="opened === hotel.id" class="hotel-details">
            <h3>О гостинице</h3><p>{{ hotel.description }}</p><p class="small muted">{{ hotel.phone }} · {{ hotel.email }} · Координаты: {{ hotel.lat }}, {{ hotel.lon }}</p>
            <h3>Номера</h3>
            <div v-for="room in rooms(hotel)" :key="room.id" class="room-option">
              <div><strong>{{ room.name }} · {{ room.area == null ? 'Площадь: нет данных' : `${room.area} м²` }} · до {{ room.capacity }} гостей</strong><p>{{ room.bed || 'Кровати: нет данных' }}. {{ room.equipment || 'Оснащение: нет данных' }}</p><p class="small">Тариф «{{ room.tariff }}» · {{ room.mealPlan }} · Бесплатная отмена за {{ room.cancelHours }} ч до дня заезда</p><strong>{{ money(room.price) }} / ночь</strong><p v-if="room.total" class="small">За весь срок: {{ money(room.total) }}</p><p class="small muted">Условия повторно проверяются при оформлении.</p></div>
              <div class="room-media"><a :href="room.image" target="_blank" rel="noopener">Иллюстрация номера</a><a v-if="room.plan" :href="room.plan" target="_blank" rel="noopener"><img :src="room.plan" :alt="`Учебная схема номера ${room.name}`" />Планировка (схема)</a><button @click="go(`book/${room.id}`)">Забронировать</button></div>
            </div>
          </div>
        </article>
      </div>
    </section>
  </div>
</template>
