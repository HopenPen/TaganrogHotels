<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import Catalog from './Catalog.vue'
import Compare from './Compare.vue'
import Booking from './Booking.vue'
import Account from './Account.vue'
import Staff from './Staff.vue'
import { catalog, session } from './store.js'
import { request } from './api.js'

const hash = ref(location.hash.slice(1) || 'catalog')
const page = computed(() => hash.value.split('/')[0])
const selected = computed(() => catalog.hotels.filter(h => session.selected.includes(h.id)))
const error = ref('')
const staffAccess = computed(() => ['staff', 'admin'].includes(session.user?.role))

function toggleHotel(id) {
  error.value = ''
  if (session.selected.includes(id)) session.selected = session.selected.filter(value => value !== id)
  else if (session.selected.length < 5) session.selected.push(id)
  else error.value = 'Можно сравнить не более пяти гостиниц. Удалите один вариант.'
}
function focusMain() { document.getElementById('main').focus() }
function openComparison() { location.hash = 'compare' }
async function navigate() {
  hash.value = location.hash.slice(1) || 'catalog'
  error.value = ''
  await nextTick()
  focusMain()
  window.scrollTo(0, 0)
}
onMounted(async () => {
  window.addEventListener('hashchange', navigate)
  try { session.user = await request('/auth/me') } catch { session.user = null }
  try {
    if (!catalog.hotels.length && page.value !== 'catalog') catalog.hotels = await request('/hotels')
    catalog.landmarks = await request('/landmarks')
    session.landmark ??= catalog.landmarks[0]?.id ?? null
  } catch (failure) { error.value = failure.message }
})
onUnmounted(() => window.removeEventListener('hashchange', navigate))
</script>

<template>
  <a class="skip-link" href="#main" @click.prevent="focusMain">Перейти к содержимому</a>
  <header class="header">
    <div class="container header-inner">
      <a class="brand" href="#catalog"><span class="brand-icon">ТГ</span><span>Таганрогские<br /><strong>гостиницы</strong></span></a>
      <nav aria-label="Основная навигация">
        <a href="#catalog" :class="{ current: page === 'catalog' }">Каталог</a>
        <a href="#compare" :class="{ current: page === 'compare' }">Сравнение <span class="count">{{ session.selected.length }}</span></a>
        <a v-if="staffAccess" href="#staff" :class="{ current: page === 'staff' }">Управление</a>
      </nav>
      <a class="account-link" href="#account">{{ session.user ? session.user.name : 'Войти' }}</a>
    </div>
  </header>
  <main id="main" class="container main" tabindex="-1">
    <div v-if="error" class="notice error" role="alert">{{ error }}<button class="text-button" @click="error = ''">Закрыть</button></div>
    <Compare v-if="page === 'compare'" @toggle-hotel="toggleHotel" />
    <Booking v-else-if="page === 'book'" :key="hash" :room-id="hash.split('/')[1]" />
    <Account v-else-if="page === 'account'" />
    <Staff v-else-if="page === 'staff'" />
    <Catalog v-else @toggle-hotel="toggleHotel" />
  </main>
  <aside v-if="selected.length && ['catalog', 'compare'].includes(page)" class="compare-tray" aria-label="Выбранные гостиницы">
    <div class="container tray-inner">
      <div><strong>К сравнению: {{ selected.length }} из 5</strong><p class="muted small">{{ selected.length < 2 ? 'Выберите минимум две гостиницы' : 'Сопоставьте цены и условия' }}</p></div>
      <div class="tray-tags"><button v-for="hotel in selected" :key="hotel.id" class="chip" :aria-label="`Убрать ${hotel.name} из сравнения`" @click="toggleHotel(hotel.id)">{{ hotel.name }} ×</button></div>
      <button :disabled="selected.length < 2" @click="openComparison">Сравнить гостиницы</button>
      <button class="text-button" @click="session.selected = []">Очистить</button>
    </div>
  </aside>
  <footer class="footer container"><span>Таганрогские гостиницы · Учебный проект</span><span>{{ catalog.demo ? 'Статические примеры гостиниц' : 'Данные гостиниц с сервера' }}</span></footer>
</template>
