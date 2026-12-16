import { api, getSession, list, setSession } from './api.js';

const app = document.querySelector('#app');
const pages = [
  ['/', 'Главная', '02'], ['/booking', 'Бронирование', '03'],
  ['/my-bookings', 'Мои бронирования', '04'], ['/schedule', 'Расписание', '05'],
  ['/about', 'О проекте', '06'], ['/auth', 'Вход', '01'],
];
const path = location.pathname;
const page = pages.find(([url]) => url === path) ?? pages[0];
const protectedPage = ['/booking', '/my-bookings'].includes(path);
const svg = {
  star: '<path d="M12 1v22M1 12h22M8 8l8 8m0-8-8 8"/>',
  user: '<circle cx="12" cy="7" r="4"/><path d="M3 22v-2a9 7 0 0 1 18 0v2Z"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M3 10h18m-12 5 2 2 4-4"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
  check: '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l4 2"/>',
  eye: '<path d="M2 12s4-6 10-6 10 6 10 6-4 6-10 6-10-6-10-6Z"/><circle cx="12" cy="12" r="2.5"/>',
};
const icon = name => `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${svg[name]}</svg>`;
const escape = value => String(value ?? '').replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[char]);
const by = id => document.getElementById(id);
const moscow = { timeZone: 'Europe/Moscow' };
const calendarDate = new Intl.DateTimeFormat('sv-SE', moscow);
const displayDate = new Intl.DateTimeFormat('ru-RU', { ...moscow, day: 'numeric', month: 'long', year: 'numeric' });
const clock = new Intl.DateTimeFormat('ru-RU', { ...moscow, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
const today = () => calendarDate.format(new Date());
const timestamp = (date, time) => `${date}T${time}:00+03:00`;
const timeRange = (start, end) => `${clock.format(new Date(start))}–${clock.format(new Date(end))}`;
const returnTo = new URLSearchParams(location.search).get('next');
const signInUrl = `/auth?${new URLSearchParams({ next: path })}`;
const selectOptions = (items, label, name = 'name') =>
  `<option value="">${label}</option>` + items.map(item =>
    `<option value="${escape(item.id)}">${escape(item[name])}</option>`).join('');

function showError(element, error, retry) {
  element.replaceChildren();
  const message = document.createElement('span');
  message.textContent = error.message;
  element.append(message);
  if (error.status === 401 && !getSession()) {
    const link = document.createElement('a');
    link.href = signInUrl;
    link.textContent = 'Войти';
    element.append(' ', link);
  } else if (retry) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'text-button';
    button.textContent = 'Повторить';
    button.onclick = retry;
    element.append(' ', button);
  }
}

function header() {
  return `<header class="header"><div class="header-inner">
    <a class="brand" href="/">${icon('star')} MAI Space</a>
    <nav aria-label="Основная навигация">${pages.slice(0, 5).map(([url, label]) =>
      `<a href="${url}" ${path === url ? 'aria-current="page"' : ''}>${label}</a>`).join('')}</nav>
    <a id="profile" class="icon-button" href="${signInUrl}" aria-label="Войти">${icon('user')}</a>
  </div></header>`;
}

function home() {
  const steps = [
    ['calendar', 'Задайте параметры', 'Выберите дату, время, корпус и нужное оборудование.'],
    ['search', 'Найдите подходящую аудиторию', 'Система подберёт свободные кабинеты по вашим условиям.'],
    ['calendar', 'Забронируйте', 'Выберите удобное время и подтвердите бронирование.'],
    ['check', 'Пользуйтесь', 'Информация о бронировании сохранится в личном кабинете.'],
  ];
  by('main').innerHTML = `<section class="hero"><p class="eyebrow">Сервис МАИ</p>
    <h1>Умный сервис подбора<br class="desktop"> и бронирования кабинетов</h1>
    <p>Находите свободные аудитории по нужным параметрам<br class="desktop"> и бронируйте их для учёбы, проектов и встреч.</p>
    <a class="button" href="/booking">Забронировать аудиторию <span aria-hidden="true">→</span></a>
  </section>
  <section class="guide"><h2>Как забронировать аудиторию?</h2>
    <ol class="steps">${steps.map(([symbol, title, copy], i) => `<li class="panel">
      <span class="step-icon">${icon(symbol)}</span><h3>${i + 1}. ${title}</h3><p>${copy}</p>
    </li>`).join('')}</ol>
  </section>`;
}

function about() {
  by('main').innerHTML = `<section class="about-grid"><div><p class="eyebrow">О проекте</p>
    <h1>MAI Space</h1><h2>Умный сервис подбора и бронирования кабинетов</h2>
    <p>Веб-приложение для автоматизированного поиска свободных аудиторий по заданным характеристикам и временным интервалам. Сервис помогает эффективно использовать учебные и рабочие пространства МАИ.</p></div>
    <aside class="panel creators"><h2 class="eyebrow">Создатели проекта</h2><dl>
      <dt>Щедрова Милана</dt><dd>Тимлид, UI/UX-дизайнер</dd>
      <dt>Ан Александра</dt><dd>Frontend-разработчик</dd>
      <dt>Астафьева Дарья</dt><dd>Backend-разработчик</dd>
      <dt>Тарасов Артём</dt><dd>Разработчик базы данных</dd>
    </dl></aside></section>`;
}

function auth() {
  by('main').innerHTML = `<section class="auth-grid">
    <div class="auth-brand"><h1>MAI Space<span aria-hidden="true">✦</span></h1>
      <p>Сервис подбора и бронирования<br> аудиторий МАИ</p></div>
    <div class="panel auth-card">
      <div class="tabs auth-tabs" aria-label="Режим авторизации">
        <button type="button" id="login-tab" aria-pressed="true">Вход</button>
        <button type="button" id="register-tab" aria-pressed="false">Регистрация</button>
      </div>
      <form id="auth-form"></form>
    </div></section>`;
  const form = by('auth-form');

  function render(register) {
    by('login-tab').setAttribute('aria-pressed', String(!register));
    by('register-tab').setAttribute('aria-pressed', String(register));
    form.innerHTML = `<label>Логин<input name="username" required maxlength="150" autocomplete="username" placeholder="Введите логин"></label>
      ${register ? `<div class="paired"><label>Имя<input name="first_name" required maxlength="150" autocomplete="given-name"></label>
      <label>Фамилия<input name="last_name" required maxlength="150" autocomplete="family-name"></label></div>
      <label>Почта<input name="email" type="email" required maxlength="254" autocomplete="email"></label>` : ''}
      <label for="password">Пароль</label><div class="password">
        <input id="password" name="password" type="password" required autocomplete="${register ? 'new-password' : 'current-password'}" placeholder="Введите пароль">
        <button class="icon-button" type="button" id="toggle-password" aria-label="Показать пароль" aria-pressed="false">${icon('eye')}</button>
      </div>
      <div id="auth-error" class="alert" role="alert"></div>
      <button class="button" type="submit">${register ? 'Зарегистрироваться' : 'Войти'}</button>`;
    by('toggle-password').onclick = () => {
      const visible = by('password').type === 'password';
      by('password').type = visible ? 'text' : 'password';
      by('toggle-password').setAttribute('aria-label', visible ? 'Скрыть пароль' : 'Показать пароль');
      by('toggle-password').setAttribute('aria-pressed', String(visible));
    };
    form.onsubmit = async event => {
      event.preventDefault();
      const submit = form.querySelector('[type=submit]');
      if (submit.disabled) return;
      const body = Object.fromEntries(new FormData(form));
      body.username = body.username.trim();
      by('auth-error').textContent = '';
      for (const button of [submit, by('login-tab'), by('register-tab')]) button.disabled = true;
      const label = submit.textContent;
      submit.textContent = 'Подождите…';
      let created = false;
      try {
        if (register) {
          await api('auth/register/', { body, publicRequest: true });
          created = true;
        }
        const tokens = await api('auth/login/', {
          body: { username: body.username, password: body.password }, publicRequest: true,
        });
        setSession({ ...tokens, username: body.username });
        location.assign(pages.slice(0, 5).some(([url]) => url === returnTo) ? returnTo : '/');
      } catch (error) {
        if (created) {
          render(false);
          form.elements.username.value = body.username;
          by('auth-error').textContent = 'Аккаунт создан. Войдите с вашим логином и паролем.';
        } else {
          by('auth-error').textContent = error.status === 401 ? 'Неверный логин или пароль.' : error.message;
        }
      } finally {
        for (const button of [submit, by('login-tab'), by('register-tab')]) button.disabled = false;
        submit.textContent = label;
      }
    };
  }
  by('login-tab').onclick = () => render(false);
  by('register-tab').onclick = () => render(true);
  render(false);
  if (returnTo === '/booking' || returnTo === '/my-bookings') {
    by('auth-error').textContent = 'Войдите, чтобы перейти к бронированиям.';
  }
}

function booking() {
  by('main').innerHTML = `<h1>Бронирование кабинетов</h1>
    <p class="intro">Найдите свободный кабинет по нужным параметрам<br class="desktop"> и забронируйте его на удобное время.</p>
    <div class="booking-grid"><form id="filters" class="panel filters">
      <h2>Параметры поиска</h2>
      <label>Дата<input type="date" name="date" min="${today()}" required></label>
      <div class="paired"><label>Начало<input type="time" name="start" min="09:00" max="21:00" required></label>
      <label>Конец<input type="time" name="end" min="09:00" max="21:00" required></label></div>
      <label>Вместимость<input type="number" name="capacity" min="1" placeholder="Не менее"></label>
      <label>Корпус<select name="building"><option value="">Все корпуса</option></select></label>
      <fieldset><legend>Оборудование</legend><div id="equipment">Загрузка…</div></fieldset>
      <p class="alert" id="filter-error" role="alert"></p>
      <button class="button" type="submit" disabled>Найти кабинеты</button>
    </form>
    <section class="results" aria-labelledby="results-title">
      <div class="results-bar"><h2 id="results-title">Свободные кабинеты</h2>
        <label class="sorting">Сортировка <select id="sort"><option value="asc">По номеру ↑</option><option value="desc">По номеру ↓</option></select></label></div>
      <p id="results-message" class="notice" role="status">Укажите дату и время, чтобы найти аудитории.</p>
      <div id="rooms"></div>
    </section></div>
    <dialog id="confirm" aria-labelledby="dialog-title">
      <h2 id="dialog-title">Подтвердите бронирование</h2>
      <p id="summary"></p><p id="dialog-status" class="alert" role="status"></p>
      <div class="dialog-actions">
        <button class="secondary" type="button" id="close-dialog">Закрыть</button>
        <button class="button" type="button" id="create-booking">Подтвердить</button>
      </div>
    </dialog>`;
  const form = by('filters');
  const submit = form.querySelector('[type=submit]');
  const dialog = by('confirm');
  const create = by('create-booking');
  let rooms = [];
  let interval;
  let selected;
  let saving = false;

  function removeRoom(id) {
    rooms = rooms.filter(room => room.id !== id);
    by('results-title').textContent = `Найдено свободных кабинетов: ${rooms.length}`;
    renderRooms();
  }

  async function loadFilters() {
    by('filter-error').textContent = '';
    try {
      const [buildings, equipment] = await Promise.all([api('buildings/'), api('equipment/')]);
      form.elements.building.innerHTML = selectOptions(list(buildings), 'Все корпуса');
      by('equipment').innerHTML = list(equipment).map(item =>
        `<label class="checkbox"><input type="checkbox" name="equipment" value="${escape(item.id)}"> ${escape(item.name)}</label>`).join('') || 'Нет данных об оборудовании';
      submit.disabled = false;
    } catch (error) {
      by('equipment').textContent = 'Оборудование недоступно';
      showError(by('filter-error'), error, loadFilters);
    }
  }

  function renderRooms() {
    const direction = by('sort').value === 'asc' ? 1 : -1;
    const sorted = [...rooms].sort((a, b) => direction * a.number.localeCompare(b.number, 'ru', { numeric: true }));
    by('rooms').innerHTML = sorted.map(room => `<article class="panel room-row">
      <div><h3>${escape(room.number)}</h3><span class="muted">${escape(room.building.name)}</span></div>
      <span>${room.capacity == null ? 'Вместимость не указана' : `${escape(room.capacity)} мест`}</span>
      <span>${room.equipment.map(item => escape(item.name)).join(' · ') || 'Оснащение не указано'}</span>
      <button class="button" type="button" data-room="${escape(room.id)}">Забронировать</button>
    </article>`).join('');
  }

  form.onsubmit = async event => {
    event.preventDefault();
    if (submit.disabled) return;
    const data = new FormData(form);
    const start = timestamp(data.get('date'), data.get('start'));
    const end = timestamp(data.get('date'), data.get('end'));
    const minutes = (Date.parse(end) - Date.parse(start)) / 60000;
    by('filter-error').textContent = '';
    if (Date.parse(start) < Date.now() || minutes < 15 || minutes > 240) {
      by('filter-error').textContent = Date.parse(start) < Date.now()
        ? 'Выберите время начала в будущем.'
        : 'Выберите интервал от 15 минут до 4 часов.';
      return;
    }
    const query = { start, end };
    if (data.get('building')) query.building = data.get('building');
    if (data.get('capacity')) query.min_capacity = data.get('capacity');
    if (data.getAll('equipment').length) query.equipment = data.getAll('equipment').join(',');
    submit.disabled = true;
    by('results-message').textContent = 'Ищем свободные аудитории…';
    by('results-title').textContent = 'Свободные кабинеты';
    rooms = [];
    renderRooms();
    try {
      const result = await api('rooms/available/', { query });
      interval = { start, end };
      rooms = result.results;
      by('results-title').textContent = `Найдено свободных кабинетов: ${result.count}`;
      by('results-message').textContent = [rooms.length ? '' : 'По вашим параметрам свободных аудиторий не найдено.',
        result.availability_note].filter(Boolean).join(' ');
      renderRooms();
    } catch (error) {
      showError(by('results-message'), error);
    } finally {
      submit.disabled = false;
    }
  };

  by('sort').onchange = renderRooms;
  by('rooms').onclick = event => {
    const button = event.target.closest('[data-room]');
    if (!button) return;
    selected = rooms.find(room => String(room.id) === button.dataset.room);
    by('summary').textContent = `Аудитория ${selected.number}, ${selected.building.name}. ${displayDate.format(new Date(interval.start))}, ${timeRange(interval.start, interval.end)}.`;
    by('dialog-status').textContent = '';
    create.hidden = false;
    dialog.showModal();
  };
  by('close-dialog').onclick = () => dialog.close();
  dialog.addEventListener('cancel', event => { if (saving) event.preventDefault(); });
  create.onclick = async () => {
    if (saving) return;
    saving = create.disabled = by('close-dialog').disabled = true;
    by('dialog-status').textContent = 'Отправляем бронирование…';
    try {
      await api('bookings/', { body: { room: selected.id, ...interval } });
      by('dialog-status').innerHTML = 'Аудитория забронирована. <a href="/my-bookings">Мои бронирования</a>';
      create.hidden = true;
      removeRoom(selected.id);
      by('close-dialog').disabled = false;
      by('close-dialog').focus();
    } catch (error) {
      showError(by('dialog-status'), error);
      if ([401, 404, 409].includes(error.status)) create.hidden = true;
      if ([404, 409].includes(error.status)) removeRoom(selected.id);
    } finally {
      saving = create.disabled = by('close-dialog').disabled = false;
    }
  };
  loadFilters();
}

function myBookings() {
  by('main').innerHTML = `<p class="eyebrow">Личный кабинет</p><h1>Мои бронирования</h1>
    <p class="intro">Здесь все ваши заявки на бронирование аудиторий.</p>
    <div class="tabs booking-tabs" aria-label="Период бронирований">
      <button id="current" type="button" aria-pressed="true">Актуальные</button>
      <button id="past" type="button" aria-pressed="false">Прошедшие</button>
    </div>
    <p id="booking-state" class="notice" role="status">Загружаем бронирования…</p><div id="booking-list"></div>`;
  let bookings;
  let past = false;
  let cancellingId = null;
  const statuses = {
    active: ['Подтверждено', 'confirmed'],
    pending: ['Ожидает подтверждения', 'pending'],
    cancelled: ['Отменено', 'cancelled'],
  };

  function render() {
    by('current').setAttribute('aria-pressed', String(!past));
    by('past').setAttribute('aria-pressed', String(past));
    if (!bookings) return;
    const items = bookings.filter(item => (Date.parse(item.end) <= Date.now()) === past);
    by('booking-state').textContent = items.length ? '' : past ? 'Прошедших бронирований пока нет.' : 'Актуальных бронирований пока нет.';
    by('booking-list').innerHTML = items.map(item => {
      const [label, style] = statuses[item.status] ?? ['Статус неизвестен', 'unknown'];
      const cancelButton = !past && item.status === 'active'
        ? `<button class="badge booking-cancel" type="button" data-cancel-booking="${escape(item.id)}"
            ${cancellingId !== null ? 'disabled' : ''}>
            ${cancellingId === item.id ? 'Отменяем…' : 'Отменить'}
           </button>`
        : '';
      return `<article class="panel booked-row">
        <div><h3>Аудитория ${escape(item.room.number)}</h3><span class="muted">${escape(item.room.building)}</span></div>
        <span>${icon('calendar')} ${displayDate.format(new Date(item.start))}</span>
        <span>${icon('clock')} ${timeRange(item.start, item.end)}</span>
        <div class="booking-actions">
            <span class="badge ${style}">${label}</span>
            ${cancelButton}
        </div>
      </article>`;
    }).join('');
  }

  async function load() {
    by('booking-state').textContent = 'Загружаем бронирования…';
    try {
      bookings = list(await api('bookings/my/'));
      render();
    } catch (error) {
      showError(by('booking-state'), error, load);
    }
  }
  by('booking-list').onclick = async event => {
    const button = event.target.closest('[data-cancel-booking]');
    if (!button || cancellingId !== null) return;

    const booking = bookings.find(item => String(item.id) === button.dataset.cancelBooking);
    if (!booking || booking.status !== 'active' || Date.parse(booking.end) <= Date.now()) return;
    if (!window.confirm(`Отменить бронирование аудитории ${booking.room.number}?`)) return;

    cancellingId = booking.id;
    render();

    let error;
    try {
        const updated = await api(`bookings/${booking.id}/cancel/`, { body: {} });
        bookings = bookings.map(item => item.id === booking.id ? updated : item);
    } catch (requestError) {
        error = requestError;
    } finally {
        cancellingId = null;
        render();
    }

    const status = by('booking-state');
    if (error) showError(status, error);
    else status.textContent = 'Бронирование отменено.';
  };
  by('current').onclick = () => { past = false; render(); };
  by('past').onclick = () => { past = true; render(); };
  load();
}

function schedule() {
  by('main').innerHTML = `<h1>Расписание</h1><p class="intro">Занятость аудиторий по корпусам и дням.</p>
    <form class="schedule-filters" id="schedule-filters">
      <label>Корпус<select name="building" disabled><option value="">Все корпуса</option></select></label>
      <label>Аудитория<select name="room" disabled><option value="">Все аудитории</option></select></label>
      <label>Дата<input type="date" name="date" value="${today()}" required></label>
    </form>
    <p class="notice" role="status" id="schedule-state">Загружаем расписание…</p>
    <section class="panel schedule-panel" id="schedule-panel" hidden>
      <div class="table-wrap" tabindex="0" role="region" aria-label="Таблица расписания">
        <table id="schedule-table"></table>
      </div>
      <div class="schedule-footer">
        <ul class="legend"><li class="lesson">Занятие</li><li class="reserved">Бронь</li><li class="mine">Моя бронь</li><li>Свободно</li></ul>
        <div id="pagination" class="pagination">
          <button type="button" class="secondary" id="previous">Назад</button>
          <span id="page-count"></span><button type="button" class="secondary" id="next">Далее</button>
        </div>
      </div>
    </section>`;
  const form = by('schedule-filters');
  const { building, room, date } = form.elements;
  const status = by('schedule-state');
  const windows = [
  ['09:00', '10:30'],
  ['10:45', '12:15'],
  ['13:00', '14:30'],
  ['14:45', '16:15'],
  ['16:30', '18:00'],
  ['18:15', '19:45'],
  ['20:00', '21:30'],
  ];
  const pageSize = 8;
  let offset = 0;
  let roomList = [];
  let revision = 0;

  async function loadSchedule() {
    const currentRevision = ++revision;
    const day = date.value;
    const selected = roomList.filter(item => !room.value || String(item.id) === room.value);
    by('schedule-panel').hidden = true;
    if (!day || !selected.length) {
      status.textContent = day ? 'Аудитории не найдены.' : 'Выберите дату.';
      return;
    }
    status.textContent = 'Загружаем расписание…';
    try {
      const records = await Promise.all(selected.slice(offset, offset + pageSize).map(item =>
        api(`rooms/${item.id}/schedule/`, { query: { date_from: day, date_to: day } })));
      if (currentRevision !== revision) return;
      const slots = windows.map(([start, end]) => ({
        label: `${start}–${end}`,
        start: Date.parse(timestamp(day, start)),
        end: Date.parse(timestamp(day, end)),
      }));
      const heading = slots.map(slot => `<th scope="col">${slot.label}</th>`).join('');
      const rows = records.map(record => `<tr><th scope="row">${escape(record.room.number)}<small>${escape(record.room.building.name)}</small></th>${
        slots.map(slot => {
          const events = record.items.filter(item => Date.parse(item.start) < slot.end && Date.parse(item.end) > slot.start);
          return `<td>${events.length ? events.map(item => {
            const type = item.is_mine ? 'mine' : item.kind === 'booking' ? 'reserved' : 'lesson';
            const title = item.is_mine ? 'Моя бронь' : item.kind === 'booking' ? 'Бронь' : item.title || 'Занятие';
            return `<div class="event ${type}">${escape(title)}<small>${timeRange(item.start, item.end)}</small></div>`;
          }).join('') : '<span aria-label="Свободно">—</span>'}</td>`;
        }).join('')
      }</tr>`).join('');
      by('schedule-table').innerHTML = `<thead><tr><th scope="col">Аудитория</th>${heading}</tr></thead><tbody>${rows}</tbody>`;
      status.textContent = records[0].availability_note || '';
      by('pagination').hidden = selected.length <= pageSize;
      by('previous').disabled = offset === 0;
      by('next').disabled = offset + pageSize >= selected.length;
      by('page-count').textContent = `${offset + 1}–${Math.min(offset + pageSize, selected.length)} из ${selected.length}`;
      by('schedule-panel').hidden = false;
    } catch (error) {
      if (currentRevision === revision) showError(status, error, loadSchedule);
    }
  }

  async function loadRooms() {
    const currentRevision = ++revision;
    room.disabled = true;
    roomList = [];
    room.innerHTML = selectOptions([], 'Все аудитории');
    by('schedule-panel').hidden = true;
    status.textContent = 'Загружаем аудитории…';
    try {
      const items = list(await api('rooms/', { query: building.value ? { building: building.value } : {} }));
      if (currentRevision !== revision) return;
      roomList = items.sort((a, b) => a.number.localeCompare(b.number, 'ru', { numeric: true }));
      room.innerHTML = selectOptions(roomList.map(item => ({
        ...item, label: building.value ? item.number : `${item.number} · ${item.building.name}`,
      })), 'Все аудитории', 'label');
      room.disabled = false;
      offset = 0;
      await loadSchedule();
    } catch (error) {
      if (currentRevision === revision) showError(status, error, loadRooms);
    }
  }

  async function init() {
    status.textContent = 'Загружаем корпуса…';
    try {
      building.innerHTML = selectOptions(list(await api('buildings/')), 'Все корпуса');
      building.disabled = false;
      await loadRooms();
    } catch (error) {
      showError(status, error, init);
    }
  }

  building.onchange = loadRooms;
  room.onchange = date.onchange = () => {
    offset = 0;
    if (!room.disabled) loadSchedule();
  };
  form.onsubmit = event => event.preventDefault();
  by('previous').onclick = () => { offset -= pageSize; loadSchedule(); };
  by('next').onclick = () => { offset += pageSize; loadSchedule(); };
  init();
}

if (protectedPage && !getSession()) {
  location.replace(signInUrl);
} else {
  app.dataset.page = page[2];
  document.title = `${page[1]} · MAI Space`;
  app.innerHTML = `${path === '/auth' ? '' : header()}<main id="main" class="container"></main>`;
  if (getSession() && by('profile')) {
    const profile = by('profile');
    profile.href = '/my-bookings';
    profile.setAttribute('aria-label', 'Личный кабинет');
    const details = document.createElement('details');
    details.className = 'profile';
    const summary = document.createElement('summary');
    summary.className = 'icon-button';
    summary.setAttribute('aria-label', 'Личный кабинет');
    summary.innerHTML = icon('user');
    const menu = document.createElement('div');
    menu.className = 'panel profile-menu';
    const signOut = document.createElement('button');
    signOut.className = 'text-button';
    signOut.textContent = 'Выйти';
    signOut.onclick = () => { setSession(null); location.assign('/auth'); };
    menu.append(profile, signOut);
    profile.className = '';
    profile.textContent = 'Мои бронирования';
    details.append(summary, menu);
    document.querySelector('.header-inner').append(details);
  }
  ({ '/': home, '/about': about, '/auth': auth, '/booking': booking, '/my-bookings': myBookings, '/schedule': schedule })[page[0]]();
}
