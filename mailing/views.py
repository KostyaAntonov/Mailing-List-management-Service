from smtplib import SMTPException

from django.conf import settings
from django.contrib import messages as django_messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.mail import send_mail
from django.shortcuts import redirect, render, get_object_or_404
from django.urls import reverse_lazy, reverse
from django.utils import timezone
from django.views import View
from django.views.generic import (
    ListView, DetailView, CreateView, UpdateView, DeleteView, TemplateView
)

from .forms import ClientForm, MessageForm, MailingForm, RegisterForm
from .mixins import OwnerRequiredMixin, ManagerRequiredMixin
from .models import Client, Message, Mailing, MailingAttempt

CACHE_TIMEOUT = 60


class IndexView(TemplateView):
    template_name = 'mailing/index.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        stats = cache.get('main_page_stats')
        if stats is None:
            now = timezone.now()
            stats = {
                'total_mailings': Mailing.objects.count(),
                'active_mailings': Mailing.objects.filter(
                    start_time__lte=now, end_time__gte=now,
                    status=Mailing.STATUS_STARTED,
                ).count(),
                'unique_recipients': Client.objects.values('email').distinct().count(),
            }
            cache.set('main_page_stats', stats, CACHE_TIMEOUT)
        context.update(stats)
        return context


class ClientListView(LoginRequiredMixin, ListView):
    model = Client
    template_name = 'mailing/client_list.html'
    context_object_name = 'clients'
    paginate_by = 10

    def get_queryset(self):
        cache_key = f'clients_list_{self.request.user.id}'
        qs = cache.get(cache_key)
        if qs is None:
            if self.request.user.groups.filter(name='managers').exists():
                qs = Client.objects.all()
            else:
                qs = Client.objects.filter(owner=self.request.user)
            cache.set(cache_key, list(qs), CACHE_TIMEOUT)
        return qs


class ClientDetailView(LoginRequiredMixin, DetailView):
    model = Client
    template_name = 'mailing/client_detail.html'
    context_object_name = 'client'


class ClientCreateView(LoginRequiredMixin, CreateView):
    model = Client
    form_class = ClientForm
    template_name = 'mailing/client_form.html'
    success_url = reverse_lazy('mailing:client_list')

    def form_valid(self, form):
        form.instance.owner = self.request.user
        cache.delete(f'clients_list_{self.request.user.id}')
        return super().form_valid(form)


class ClientUpdateView(OwnerRequiredMixin, UpdateView):
    model = Client
    form_class = ClientForm
    template_name = 'mailing/client_form.html'
    success_url = reverse_lazy('mailing:client_list')

    def form_valid(self, form):
        cache.delete(f'clients_list_{self.request.user.id}')
        return super().form_valid(form)


class ClientDeleteView(OwnerRequiredMixin, DeleteView):
    model = Client
    template_name = 'mailing/client_confirm_delete.html'
    success_url = reverse_lazy('mailing:client_list')

    def form_valid(self, form):
        cache.delete(f'clients_list_{self.request.user.id}')
        return super().form_valid(form)


class MessageListView(LoginRequiredMixin, ListView):
    model = Message
    template_name = 'mailing/message_list.html'
    context_object_name = 'message_list'
    paginate_by = 10

    def get_queryset(self):
        cache_key = f'messages_list_{self.request.user.id}'
        qs = cache.get(cache_key)
        if qs is None:
            if self.request.user.groups.filter(name='managers').exists():
                qs = Message.objects.all()
            else:
                qs = Message.objects.filter(owner=self.request.user)
            cache.set(cache_key, list(qs), CACHE_TIMEOUT)
        return qs


class MessageDetailView(LoginRequiredMixin, DetailView):
    model = Message
    template_name = 'mailing/message_detail.html'
    context_object_name = 'message'


class MessageCreateView(LoginRequiredMixin, CreateView):
    model = Message
    form_class = MessageForm
    template_name = 'mailing/message_form.html'
    success_url = reverse_lazy('mailing:message_list')

    def form_valid(self, form):
        form.instance.owner = self.request.user
        cache.delete(f'messages_list_{self.request.user.id}')
        return super().form_valid(form)


class MessageUpdateView(OwnerRequiredMixin, UpdateView):
    model = Message
    form_class = MessageForm
    template_name = 'mailing/message_form.html'
    success_url = reverse_lazy('mailing:message_list')

    def form_valid(self, form):
        cache.delete(f'messages_list_{self.request.user.id}')
        return super().form_valid(form)


class MessageDeleteView(OwnerRequiredMixin, DeleteView):
    model = Message
    template_name = 'mailing/message_confirm_delete.html'
    success_url = reverse_lazy('mailing:message_list')

    def form_valid(self, form):
        cache.delete(f'messages_list_{self.request.user.id}')
        return super().form_valid(form)


class MailingListView(LoginRequiredMixin, ListView):
    model = Mailing
    template_name = 'mailing/mailing_list.html'
    context_object_name = 'mailings'
    paginate_by = 10

    def get_queryset(self):
        cache_key = f'mailings_list_{self.request.user.id}'
        qs = cache.get(cache_key)
        if qs is None:
            if self.request.user.groups.filter(name='managers').exists():
                qs = Mailing.objects.select_related('message').all()
            else:
                qs = Mailing.objects.select_related('message').filter(owner=self.request.user)
            cache.set(cache_key, list(qs), CACHE_TIMEOUT)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        for mailing in context['mailings']:
            mailing.update_status()
        return context


class MailingDetailView(LoginRequiredMixin, DetailView):
    model = Mailing
    template_name = 'mailing/mailing_detail.html'
    context_object_name = 'mailing'

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        obj.update_status()
        return obj


class MailingCreateView(LoginRequiredMixin, CreateView):
    model = Mailing
    form_class = MailingForm
    template_name = 'mailing/mailing_form.html'
    success_url = reverse_lazy('mailing:mailing_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        form.instance.owner = self.request.user
        cache.delete(f'mailings_list_{self.request.user.id}')
        cache.delete('main_page_stats')
        return super().form_valid(form)


class MailingUpdateView(OwnerRequiredMixin, UpdateView):
    model = Mailing
    form_class = MailingForm
    template_name = 'mailing/mailing_form.html'
    success_url = reverse_lazy('mailing:mailing_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        cache.delete(f'mailings_list_{self.request.user.id}')
        cache.delete('main_page_stats')
        return super().form_valid(form)


class MailingDeleteView(OwnerRequiredMixin, DeleteView):
    model = Mailing
    template_name = 'mailing/mailing_confirm_delete.html'
    success_url = reverse_lazy('mailing:mailing_list')

    def form_valid(self, form):
        cache.delete(f'mailings_list_{self.request.user.id}')
        cache.delete('main_page_stats')
        return super().form_valid(form)


from django.contrib.auth.decorators import login_required


@login_required
def send_mailing(request, pk):
    mailing = get_object_or_404(Mailing, pk=pk)

    if mailing.owner != request.user and not request.user.groups.filter(name='managers').exists():
        django_messages.error(request, 'У вас нет прав для отправки этой рассылки.')
        return redirect('mailing:mailing_detail', pk=pk)

    mailing.update_status()
    now = timezone.now()

    if now < mailing.start_time or now > mailing.end_time:
        django_messages.error(
            request,
            f'Отправка запрещена. Текущее время вне диапазона '
            f'({mailing.start_time} — {mailing.end_time}).'
        )
        return redirect('mailing:mailing_detail', pk=pk)

    if not mailing.is_active:
        django_messages.error(request, 'Рассылка отключена менеджером.')
        return redirect('mailing:mailing_detail', pk=pk)

    recipients = mailing.recipients.all()
    if not recipients.exists():
        django_messages.warning(request, 'У рассылки нет получателей.')
        return redirect('mailing:mailing_detail', pk=pk)

    attempts_to_create = []
    success_count = 0
    fail_count = 0

    for recipient in recipients:
        try:
            send_mail(
                subject=mailing.message.subject,
                message=mailing.message.body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[recipient.email],
                fail_silently=False,
            )
            attempts_to_create.append(MailingAttempt(
                mailing=mailing, recipient=recipient,
                status=MailingAttempt.STATUS_SUCCESS,
                server_response='OK',
            ))
            success_count += 1
        except SMTPException as e:
            attempts_to_create.append(MailingAttempt(
                mailing=mailing, recipient=recipient,
                status=MailingAttempt.STATUS_FAILED,
                server_response=str(e),
            ))
            fail_count += 1
        except Exception as e:
            attempts_to_create.append(MailingAttempt(
                mailing=mailing, recipient=recipient,
                status=MailingAttempt.STATUS_FAILED,
                server_response=f'Ошибка: {str(e)}',
            ))
            fail_count += 1

    if attempts_to_create:
        MailingAttempt.objects.bulk_create(attempts_to_create)

    django_messages.success(
        request,
        f'Рассылка завершена. Успешно: {success_count}, Ошибок: {fail_count}.'
    )
    cache.delete(f'attempts_list_{mailing.id}')
    cache.delete(f'stats_{request.user.id}')
    return redirect('mailing:mailing_detail', pk=pk)


class AttemptListView(LoginRequiredMixin, ListView):
    model = MailingAttempt
    template_name = 'mailing/attempt_list.html'
    context_object_name = 'attempts'
    paginate_by = 20

    def get_queryset(self):
        mailing_id = self.kwargs.get('mailing_pk')
        cache_key = f'attempts_list_{mailing_id}'
        qs = cache.get(cache_key)
        if qs is None:
            qs = list(MailingAttempt.objects.filter(
                mailing_id=mailing_id
            ).select_related('recipient'))
            cache.set(cache_key, qs, CACHE_TIMEOUT)
        return qs


class StatsView(LoginRequiredMixin, TemplateView):
    template_name = 'mailing/stats.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        cache_key = f'stats_{self.request.user.id}'
        stats = cache.get(cache_key)

        if stats is None:
            is_manager = self.request.user.groups.filter(name='managers').exists()
            mailings = Mailing.objects.all() if is_manager else Mailing.objects.filter(owner=self.request.user)
            mailing_ids = mailings.values_list('id', flat=True)

            successful = MailingAttempt.objects.filter(
                mailing_id__in=mailing_ids, status=MailingAttempt.STATUS_SUCCESS,
            ).count()
            failed = MailingAttempt.objects.filter(
                mailing_id__in=mailing_ids, status=MailingAttempt.STATUS_FAILED,
            ).count()

            stats = {
                'total_attempts': successful + failed,
                'successful': successful,
                'failed': failed,
                'sent_messages': successful,
            }
            cache.set(cache_key, stats, CACHE_TIMEOUT)

        context.update(stats)
        return context


class RegisterView(View):
    template_name = 'mailing/register.html'

    def get(self, request):
        return render(request, self.template_name, {'form': RegisterForm()})

    def post(self, request):
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.set_password(form.cleaned_data['password'])
            user.is_active = False
            user.save()

            import hashlib, time
            raw = f'{user.id}{user.email}{time.time()}{settings.SECRET_KEY}'
            token = hashlib.sha256(raw.encode()).hexdigest()
            cache.set(f'email_confirm_{token}', user.id, timeout=86400)

            confirmation_link = request.build_absolute_uri(
                reverse('mailing:confirm_email', args=[token])
            )

            try:
                send_mail(
                    subject='Подтверждение регистрации',
                    message=f'Здравствуйте, {user.username}!\n\n'
                            f'Для подтверждения перейдите по ссылке:\n{confirmation_link}\n\n'
                            f'Ссылка действительна 24 часа.',
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[user.email],
                    fail_silently=False,
                )
                django_messages.success(request, 'Регистрация успешна! Проверьте email.')
            except Exception:
                user.is_active = True
                user.save()
                django_messages.warning(request, 'Не удалось отправить письмо. Аккаунт активирован.')

            return redirect('login')
        return render(request, self.template_name, {'form': form})


def confirm_email(request, token):
    user_id = cache.get(f'email_confirm_{token}')
    if user_id:
        try:
            user = User.objects.get(id=user_id)
            user.is_active = True
            user.save()
            cache.delete(f'email_confirm_{token}')
            django_messages.success(request, 'Email подтверждён! Теперь вы можете войти.')
        except User.DoesNotExist:
            django_messages.error(request, 'Пользователь не найден.')
    else:
        django_messages.error(request, 'Ссылка недействительна или истекла.')
    return redirect('login')


class UserListView(ManagerRequiredMixin, ListView):
    model = User
    template_name = 'mailing/user_list.html'
    context_object_name = 'users'

    def get_queryset(self):
        return User.objects.all().order_by('username')


@login_required
def toggle_user_active(request, pk):
    if not request.user.groups.filter(name='managers').exists():
        django_messages.error(request, 'Доступ запрещён.')
        return redirect('mailing:index')
    user = get_object_or_404(User, pk=pk)
    if user == request.user:
        django_messages.error(request, 'Нельзя заблокировать себя.')
        return redirect('mailing:user_list')
    user.is_active = not user.is_active
    user.save()
    status_text = 'разблокирован' if user.is_active else 'заблокирован'
    django_messages.success(request, f'Пользователь {user.username} {status_text}.')
    return redirect('mailing:user_list')


@login_required
def toggle_mailing_active(request, pk):
    if not request.user.groups.filter(name='managers').exists():
        django_messages.error(request, 'Доступ запрещён.')
        return redirect('mailing:index')
    mailing = get_object_or_404(Mailing, pk=pk)
    mailing.is_active = not mailing.is_active
    mailing.save()
    status_text = 'включена' if mailing.is_active else 'отключена'
    django_messages.success(request, f'Рассылка {status_text}.')
    return redirect('mailing:mailing_detail', pk=pk)
