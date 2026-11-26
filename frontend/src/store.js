import { reactive } from 'vue'
import { hotels, landmarks } from './data.js'

// Только общие данные интерфейса. Пользователь приходит из FastAPI.
export const session = reactive({
  user: null,
  selected: [],
  choices: {},
  priorities: ['price', 'parking'],
  landmark: 'stairs',
  pendingRoom: null,
  trip: { checkIn: '', checkOut: '', guests: 2 },
})

// Статические примеры заменяются ответом сервера, но не изменяются формами.
export const catalog = reactive({ hotels, landmarks, demo: true })
