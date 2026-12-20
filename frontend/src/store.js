import { reactive } from 'vue'

// Только общие данные интерфейса. Пользователь приходит из FastAPI.
export const session = reactive({
  user: null,
  selected: [],
  choices: {},
  priorities: ['price', 'parking'],
  landmark: null,
  pendingRoom: null,
  trip: { checkIn: '', checkOut: '', guests: 2 },
})

export const catalog = reactive({ hotels: [], landmarks: [], demo: false })
