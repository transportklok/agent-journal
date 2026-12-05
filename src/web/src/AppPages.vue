<script setup>
import SwitchCase from "./kit/SwitchCase.vue";
import AboutPage from "./pages/AboutPage.vue";
import CallPage from "./pages/CallPage.vue";
import FilePage from "./pages/FilePage.vue";
import AttachmentsPage from "./pages/AttachmentsPage.vue";
import FilesPage from "./pages/FilesPage.vue";
import GitPage from "./pages/GitPage.vue";
import Home from "./pages/Home.vue";
import Index from "./pages/Index.vue";
import IntegrationsPage from "./pages/IntegrationsPage.vue";
import PluginsPage from "./pages/PluginsPage.vue";
import ResourcesPage from "./pages/ResourcesPage.vue";
import SearchPage from "./pages/SearchPage.vue";
import SecretsPage from "./pages/SecretsPage.vue";
import TeamPage from "./pages/TeamPage.vue";
import WorkerHome from "./pages/WorkerHome.vue";
import SettingsPage from "./pages/SettingsPage.vue";
import SkillsPage from "./pages/SkillsPage.vue";
import AgentProfilesPage from "./pages/AgentProfilesPage.vue";
import {route} from "./route.js";

defineProps({page: {type: String, required: true}});
</script>

<template>
    <SwitchCase :value="page">
        <template #home><Home /></template>
        <template #call><CallPage /></template>
        <template #settings><SettingsPage /></template>
        <template #search><SearchPage /></template>
        <template #attachments><AttachmentsPage /></template>
        <template #files><FilesPage /></template>
        <template #git><GitPage /></template>
        <template #skills><SkillsPage /></template>
        <template #profiles><AgentProfilesPage /></template>
        <template #about><AboutPage /></template>
        <template #plugins><PluginsPage /></template>
        <template #secrets><SecretsPage /></template>
        <template #team><TeamPage /></template>
        <template #worker><WorkerHome /></template>
        <template #mcp><IntegrationsPage /></template>
        <template #resources><ResourcesPage /></template>
        <template #file><FilePage /></template>
        <template #default><Index :table="route.page" /></template>
    </SwitchCase>
</template>
