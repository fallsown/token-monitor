import { createApp } from "vue";
import { Delete, Edit, Plus, ArrowRight, Check, Clock, List, MoreFilled } from "@element-plus/icons-vue";
import ElementPlus from "element-plus";
import "element-plus/dist/index.css";
import App from "./App.vue";
import "./styles.css";

const app = createApp(App);

app.use(ElementPlus);
app.component("IconDelete", Delete);
app.component("IconEdit", Edit);
app.component("IconPlus", Plus);
app.component("IconArrowRight", ArrowRight);
app.component("IconCheck", Check);
app.component("IconClock", Clock);
app.component("IconList", List);
app.component("IconMore", MoreFilled);
app.mount("#app");
