const API_BASE = "/api";
const DEFAULT_PAGE_SIZE = 20;
const MUNICIPIOS_LIMIT = 300;

const charts = {
  casosMes: null,
  uf: null,
  municipio: null,
  sexo: null,
  classificacao: null,
};

const state = {
  page: 1,
  pageSize: DEFAULT_PAGE_SIZE,
  total: 0,
};

function qs(id) {
  return document.getElementById(id);
}

function formatNumber(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "-";
  }
  return new Intl.NumberFormat("pt-BR").format(Number(value));
}

function setLoading(isLoading) {
  qs("loadingOverlay").classList.toggle("d-none", !isLoading);
}

function showError(message) {
  const el = qs("erroContainer");
  el.textContent = message;
  el.classList.remove("d-none");
}

function clearError() {
  qs("erroContainer").classList.add("d-none");
}

function getCurrentFilters() {
  return {
    ano: qs("filtroAno").value,
    uf: qs("filtroUf").value,
    municipio: qs("filtroMunicipio").value,
    sexo: qs("filtroSexo").value,
    classificacao: qs("filtroClassificacao").value,
  };
}

function toQuery(params) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && String(value).trim() !== "") {
      query.append(key, value);
    }
  });
  return query.toString();
}

async function fetchJson(path, params = {}) {
  const query = toQuery(params);
  const url = query ? `${path}?${query}` : path;
  const response = await fetch(url);

  if (!response.ok) {
    let errorText = `Erro ${response.status}`;
    try {
      const payload = await response.json();
      if (payload.error) {
        errorText = payload.error;
      }
    } catch (err) {
      // noop
    }
    throw new Error(errorText);
  }

  return response.json();
}

function setSelectOptions(selectEl, options, defaultLabel) {
  const previousValue = selectEl.value;
  selectEl.innerHTML = "";

  const defaultOption = document.createElement("option");
  defaultOption.value = "";
  defaultOption.textContent = defaultLabel;
  selectEl.appendChild(defaultOption);

  options.forEach((option) => {
    const item = document.createElement("option");
    item.value = option.value;
    item.textContent = option.label;
    selectEl.appendChild(item);
  });

  if (previousValue) {
    selectEl.value = previousValue;
  }
}

function mapHospitalizado(value) {
  if (value === 1 || value === "1" || value === true) {
    return "Sim";
  }
  if (value === 0 || value === "0" || value === false) {
    return "Nao";
  }
  return "-";
}

function mapObito(value) {
  if (value === 1 || value === "1" || value === true) {
    return "Sim";
  }
  if (value === 0 || value === "0" || value === false) {
    return "Nao";
  }
  return "-";
}

function destroyChart(chartKey) {
  if (charts[chartKey]) {
    charts[chartKey].destroy();
    charts[chartKey] = null;
  }
}

function handleChartEmpty(chartKey, canvasId, emptyId, hasData) {
  const canvas = qs(canvasId);
  const empty = qs(emptyId);

  if (hasData) {
    canvas.classList.remove("d-none");
    empty.classList.add("d-none");
  } else {
    destroyChart(chartKey);
    canvas.classList.add("d-none");
    empty.classList.remove("d-none");
  }
}

async function loadResumo() {
  const resumo = await fetchJson(`${API_BASE}/resumo`);

  qs("cardTotalRegistros").textContent = formatNumber(resumo.total_registros);
  qs("cardTotalUfs").textContent = formatNumber(resumo.total_ufs);
  qs("cardTotalMunicipios").textContent = formatNumber(resumo.total_municipios);
  qs("cardTotalHospitalizados").textContent = formatNumber(resumo.total_hospitalizados);
  qs("cardTotalObitos").textContent = formatNumber(resumo.total_obitos);

  if (resumo.ano_min && resumo.ano_max) {
    qs("cardIntervaloAnos").textContent = `${resumo.ano_min} - ${resumo.ano_max}`;
  } else {
    qs("cardIntervaloAnos").textContent = "-";
  }
}

async function loadFiltrosBase() {
  const filtros = await fetchJson(`${API_BASE}/filtros`);

  setSelectOptions(
    qs("filtroAno"),
    (filtros.anos || []).map((ano) => ({ value: String(ano), label: String(ano) })),
    "Todos"
  );

  setSelectOptions(
    qs("filtroUf"),
    (filtros.ufs || []).map((uf) => ({
      value: uf.codigo,
      label: uf.sigla ? `${uf.sigla} (${uf.codigo})` : String(uf.codigo),
    })),
    "Todas"
  );

  setSelectOptions(
    qs("filtroSexo"),
    (filtros.sexos || []).map((sexo) => ({ value: sexo, label: sexo })),
    "Todos"
  );
}

async function loadFiltroClassificacao() {
  const data = await fetchJson(`${API_BASE}/distribuicao-classificacao`);
  const classificacoes = data.map((item) => item.classificacao).filter(Boolean);

  setSelectOptions(
    qs("filtroClassificacao"),
    classificacoes.map((c) => ({ value: c, label: c })),
    "Todas"
  );
}

async function loadFiltroMunicipioCascata() {
  const ano = qs("filtroAno").value;
  const uf = qs("filtroUf").value;

  const filtros = await fetchJson(`${API_BASE}/filtros`, {
    ano,
    uf,
    include_municipios: "true",
    municipios_limit: MUNICIPIOS_LIMIT,
  });

  setSelectOptions(
    qs("filtroMunicipio"),
    (filtros.municipios || []).map((m) => ({
      value: m.codigo,
      label: m.nome ? `${m.nome} (${m.codigo})` : String(m.codigo),
    })),
    "Todos"
  );
}

async function loadCasosPorMes(filters) {
  const data = await fetchJson(`${API_BASE}/casos-por-mes`, filters);
  handleChartEmpty("casosMes", "chartCasosMes", "emptyCasosMes", data.length > 0);
  if (!data.length) {
    return;
  }

  const labels = data.map((item) => `${item.ano}/${String(item.mes).padStart(2, "0")}`);
  const values = data.map((item) => item.total);

  destroyChart("casosMes");
  charts.casosMes = new Chart(qs("chartCasosMes"), {
    type: "line",
    data: {
      labels,
      datasets: [{
        label: "Casos",
        data: values,
        borderColor: "#0f5ab8",
        backgroundColor: "rgba(15, 90, 184, 0.2)",
        tension: 0.25,
        fill: true,
        pointRadius: 2,
      }],
    },
    options: {
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: { y: { beginAtZero: true } },
    },
  });
}

async function loadCasosPorUf(filters) {
  const data = await fetchJson(`${API_BASE}/casos-por-uf`, filters);
  handleChartEmpty("uf", "chartUf", "emptyUf", data.length > 0);
  if (!data.length) {
    return;
  }

  const labels = data.map((item) => item.uf_sigla || item.uf_codigo);
  const values = data.map((item) => item.total);

  destroyChart("uf");
  charts.uf = new Chart(qs("chartUf"), {
    type: "bar",
    data: {
      labels,
      datasets: [{
        label: "Casos",
        data: values,
        backgroundColor: "#1f86d6",
        borderRadius: 6,
      }],
    },
    options: {
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: { y: { beginAtZero: true } },
    },
  });
}

async function loadCasosPorMunicipio(filters) {
  const data = await fetchJson(`${API_BASE}/casos-por-municipio`, {
    ...filters,
    limit: 10,
  });

  handleChartEmpty("municipio", "chartMunicipio", "emptyMunicipio", data.length > 0);
  if (!data.length) {
    return;
  }

  const labels = data.map((item) => item.municipio_nome || item.municipio_codigo);
  const values = data.map((item) => item.total);

  destroyChart("municipio");
  charts.municipio = new Chart(qs("chartMunicipio"), {
    type: "bar",
    data: {
      labels,
      datasets: [{
        label: "Casos",
        data: values,
        backgroundColor: "#12a57c",
        borderRadius: 6,
      }],
    },
    options: {
      indexAxis: "y",
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: { x: { beginAtZero: true } },
    },
  });
}

async function loadDistribuicaoSexo(filters) {
  const data = await fetchJson(`${API_BASE}/distribuicao-sexo`, filters);
  handleChartEmpty("sexo", "chartSexo", "emptySexo", data.length > 0);
  if (!data.length) {
    return;
  }

  destroyChart("sexo");
  charts.sexo = new Chart(qs("chartSexo"), {
    type: "doughnut",
    data: {
      labels: data.map((item) => item.sexo),
      datasets: [{
        data: data.map((item) => item.total),
        backgroundColor: ["#1266d6", "#25b79f", "#ffb703", "#8d99ae"],
      }],
    },
    options: {
      maintainAspectRatio: false,
      plugins: { legend: { position: "bottom" } },
    },
  });
}

async function loadDistribuicaoClassificacao(filters) {
  const data = await fetchJson(`${API_BASE}/distribuicao-classificacao`, filters);
  handleChartEmpty("classificacao", "chartClassificacao", "emptyClassificacao", data.length > 0);
  if (!data.length) {
    return;
  }

  destroyChart("classificacao");
  charts.classificacao = new Chart(qs("chartClassificacao"), {
    type: "doughnut",
    data: {
      labels: data.map((item) => item.classificacao),
      datasets: [{
        data: data.map((item) => item.total),
        backgroundColor: ["#1266d6", "#0db39e", "#f4a261", "#e76f51", "#8d99ae", "#8338ec"],
      }],
    },
    options: {
      maintainAspectRatio: false,
      plugins: { legend: { position: "bottom" } },
    },
  });
}

function renderTableRows(items) {
  const tbody = qs("casosTableBody");

  if (!items.length) {
    tbody.innerHTML = '<tr><td colspan="9" class="text-center text-muted py-4">Sem dados para os filtros selecionados.</td></tr>';
    return;
  }

  tbody.innerHTML = items.map((item) => {
    const ufDisplay = item.uf_sigla ? `${item.uf_sigla} (${item.uf_codigo || "-"})` : (item.uf_codigo || "-");
    const municipioDisplay = item.municipio_nome || item.municipio_codigo || "-";

    return `
      <tr>
        <td>${item.dt_notific || "-"}</td>
        <td>${item.ano_notificacao ?? "-"}</td>
        <td>${ufDisplay}</td>
        <td>${municipioDisplay}</td>
        <td>${item.sexo || "-"}</td>
        <td>${item.idade_anos_aprox ?? "-"}</td>
        <td>${item.classi_fin || "-"}</td>
        <td>${mapHospitalizado(item.hospitalizado)}</td>
        <td>${mapObito(item.obito)}</td>
      </tr>
    `;
  }).join("");
}

function updatePaginationInfo() {
  const pageTotal = Math.max(1, Math.ceil(state.total / state.pageSize));
  qs("pageInfo").textContent = `Pagina ${state.page} de ${pageTotal}`;
  qs("btnPrevPage").disabled = state.page <= 1;
  qs("btnNextPage").disabled = state.page >= pageTotal;
}

async function loadTabelaCasos(filters) {
  const payload = await fetchJson(`${API_BASE}/casos`, {
    ...filters,
    page: state.page,
    page_size: state.pageSize,
  });

  state.total = payload.total || 0;
  qs("tableTotalInfo").textContent = `Total: ${formatNumber(state.total)}`;
  renderTableRows(payload.results || []);
  updatePaginationInfo();
}

async function refreshDashboard() {
  clearError();
  setLoading(true);

  try {
    const filters = getCurrentFilters();

    await Promise.all([
      loadCasosPorMes(filters),
      loadCasosPorUf(filters),
      loadCasosPorMunicipio(filters),
      loadDistribuicaoSexo(filters),
      loadDistribuicaoClassificacao(filters),
      loadTabelaCasos(filters),
    ]);
  } catch (error) {
    showError(`Falha ao carregar dashboard: ${error.message}`);
  } finally {
    setLoading(false);
  }
}

function limparFiltros() {
  qs("filtroAno").value = "";
  qs("filtroUf").value = "";
  qs("filtroMunicipio").value = "";
  qs("filtroSexo").value = "";
  qs("filtroClassificacao").value = "";
  state.page = 1;
}

function registerEvents() {
  qs("btnAplicarFiltros").addEventListener("click", async () => {
    state.page = 1;
    await refreshDashboard();
  });

  qs("btnLimparFiltros").addEventListener("click", async () => {
    limparFiltros();
    await loadFiltroMunicipioCascata();
    await refreshDashboard();
  });

  qs("filtroAno").addEventListener("change", loadFiltroMunicipioCascata);
  qs("filtroUf").addEventListener("change", loadFiltroMunicipioCascata);

  qs("btnPrevPage").addEventListener("click", async () => {
    if (state.page > 1) {
      state.page -= 1;
      await refreshDashboard();
    }
  });

  qs("btnNextPage").addEventListener("click", async () => {
    const maxPage = Math.max(1, Math.ceil(state.total / state.pageSize));
    if (state.page < maxPage) {
      state.page += 1;
      await refreshDashboard();
    }
  });
}

async function bootstrapDashboard() {
  setLoading(true);
  clearError();

  try {
    await Promise.all([loadResumo(), loadFiltrosBase(), loadFiltroClassificacao()]);
    setSelectOptions(qs("filtroMunicipio"), [], "Selecione ano/UF para listar");
    registerEvents();
    await refreshDashboard();
  } catch (error) {
    showError(`Falha ao inicializar dashboard: ${error.message}`);
  } finally {
    setLoading(false);
  }
}

document.addEventListener("DOMContentLoaded", bootstrapDashboard);
