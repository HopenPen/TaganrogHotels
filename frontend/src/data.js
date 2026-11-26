// Все гостиницы и контакты вымышлены и нужны только для демонстрации.
export const landmarks = [
  { id: 'stairs', name: 'Каменная лестница', lat: 47.2094, lon: 38.9356 },
  { id: 'theatre', name: 'Театр имени А. П. Чехова', lat: 47.2129, lon: 38.9176 },
  { id: 'station', name: 'Вокзал Таганрог-1', lat: 47.2403, lon: 38.9011 },
]

const names = ['Приморская', 'У Чеховской', 'Старый город', 'Маяк', 'Петровская', 'Южный двор']
const addresses = ['Портовая ул., 12', 'Чеховская ул., 24', 'Греческая ул., 18', 'Адмиральская ул., 7', 'Петровская ул., 32', 'Садовая ул., 16']
const prices = [3200, 2800, 3600, 4200, 3000, 2600]
const coordinates = [[47.207, 38.938], [47.214, 38.919], [47.211, 38.928], [47.203, 38.945], [47.215, 38.924], [47.228, 38.912]]
const features = ['Терраса с видом на залив', 'Небольшая библиотека в холле', 'Дворик в историческом центре', 'Панорамная терраса', 'Номера с рабочим местом', 'Тихий внутренний сад']

export const hotels = names.map((name, i) => ({
  id: i + 1, name, address: addresses[i], lat: coordinates[i][0], lon: coordinates[i][1],
  phone: '+7 (000) 000-00-00', email: `hotel${i + 1}@example.com`,
  description: `${name} — небольшая гостиница для знакомства с Таганрогом и спокойного отдыха. ${features[i]}.`,
  feature: features[i], parking: [true, null, false, true, false, true][i], wifi: true,
  image: '/hotel.svg', archived: false,
  rooms: [
    { id: `${i + 1}-1`, name: 'Стандарт', category: 'Стандарт', capacity: 2, area: 20, bed: 'Двуспальная кровать', price: prices[i], breakfast: false, cancel: i !== 2, tariff: 'Гибкий', equipment: 'Wi-Fi, кондиционер, телевизор', image: '/hotel.svg', plan: '/plan.svg', archived: false },
    { id: `${i + 1}-2`, name: 'Семейный', category: 'Семейный', capacity: 4, area: 32, bed: 'Двуспальная кровать и диван', price: prices[i] + 1600, breakfast: true, cancel: true, tariff: 'С завтраком', equipment: 'Wi-Fi, кондиционер, телевизор, чайник', image: '/hotel.svg', plan: '/plan.svg', archived: false },
  ],
}))
