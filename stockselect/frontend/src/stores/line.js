import { ref } from 'vue'
import { defineStore } from 'pinia'
import { getLineSwitch, setLineSwitch } from '../api'

/** LINE 通知的總開關，只有管理者讀得到。on 是 null：還沒讀到。 */
export const useLineStore = defineStore('line', () => {
  const on = ref(null)

  async function load() {
    on.value = (await getLineSwitch()).on
  }

  async function turn(value) {
    on.value = (await setLineSwitch(value)).on
  }

  return { on, load, turn }
})
