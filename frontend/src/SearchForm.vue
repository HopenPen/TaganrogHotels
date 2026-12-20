<script setup>
import { reactive, ref, watch } from 'vue'
import { session } from './store.js'

const emit = defineEmits(['search'])
const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Moscow' }).format(new Date())
const draft = reactive({ ...session.trip })
const error = ref('')
watch(() => session.trip, trip => Object.assign(draft, trip), { deep: true })
function search() {
  error.value = ''
  if (!draft.checkIn || !draft.checkOut) error.value = 'Укажите обе даты.'
  else if (draft.checkIn < today) error.value = 'Дата заезда не может быть в прошлом.'
  else if (draft.checkOut <= draft.checkIn) error.value = 'Выезд должен быть позже заезда.'
  else if (!Number.isInteger(draft.guests) || draft.guests < 1 || draft.guests > 8) error.value = 'Укажите от 1 до 8 гостей.'
  if (!error.value) { Object.assign(session.trip, draft); emit('search') }
}
</script>

<template>
  <form class="search-panel" @submit.prevent="search">
    <div class="search-fields">
      <label>Заезд<input v-model="draft.checkIn" type="date" :min="today" required /></label>
      <label>Выезд<input v-model="draft.checkOut" type="date" :min="draft.checkIn" required /></label>
      <label>Гости<select v-model.number="draft.guests"><option v-for="count in 8" :key="count" :value="count">{{ count }} {{ count === 1 ? 'гость' : count < 5 ? 'гостя' : 'гостей' }}</option></select></label>
      <button type="submit">Найти номера</button>
    </div>
    <p v-if="error" class="error-text" role="alert">{{ error }}</p>
  </form>
</template>
