from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, F, Max, Prefetch, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from django.views.static import serve as static_serve

from .forms import (
    LearningQuestForm,
    QuestQuestionFormSet,
    QuestSubmissionForm,
    RegistrationForm,
    StudentSearchForm,
    UserDetailsForm,
    UserProfileForm,
)
from .models import (
    LearningQuest,
    QuestAttempt,
    QuestQuestion,
    QuestSubmission,
    StoredMediaFile,
    UserProfile,
)


def serve_media(request, path):
    clean_path = path.lstrip('/')
    media_file = StoredMediaFile.objects.filter(name=clean_path).first()
    if media_file is not None:
        response = HttpResponse(bytes(media_file.data), content_type=media_file.content_type)
        response['Cache-Control'] = 'public, max-age=86400'
        return response
    return static_serve(request, clean_path, document_root=settings.MEDIA_ROOT)


def page_not_found(request, exception):
    return render(request, '404.html', status=404)


def server_error(request):
    return render(request, '500.html', status=500)


def home(request):
    if request.user.is_authenticated:
        return redirect('dashboard_redirect')
    return redirect('login')


@require_http_methods(['GET', 'POST'])
def register(request):
    if request.user.is_authenticated:
        return redirect('dashboard_redirect')

    form = RegistrationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            user = form.save()
            UserProfile.objects.create(user=user, role='STUDENT')
        messages.success(request, 'Your account was created. You can now log in.')
        return redirect('login')

    return render(request, 'accounts/register.html', {'form': form})


@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, 'You have been logged out.')
    return redirect('login')


@login_required
def dashboard_redirect(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if profile.role == 'TEACHER':
        return redirect('teacher_dashboard')
    return redirect('student_dashboard')


def role_required(role):
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            profile, _ = UserProfile.objects.get_or_create(user=request.user)
            if profile.role != role:
                messages.error(request, 'You do not have permission to view that dashboard.')
                return redirect('dashboard_redirect')
            return view_func(request, *args, **kwargs)

        return wrapped

    return decorator


@role_required('STUDENT')
def student_dashboard(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    return render(request, 'accounts/student_dashboard.html', {
        'profile': profile,
        'quest_count': LearningQuest.objects.filter(
            is_published=True,
            creator_id=profile.teacher_id,
            **({'grade_level': profile.grade_level} if profile.grade_level else {}),
        ).count(),
        'completed_count': QuestSubmission.objects.filter(learner=request.user).count(),
    })


@role_required('TEACHER')
def teacher_dashboard(request):
    student_count = UserProfile.objects.filter(
        role='STUDENT',
        teacher=request.user,
    ).count()
    return render(request, 'accounts/teacher_dashboard.html', {
        'student_count': student_count,
        'quest_count': LearningQuest.objects.filter(creator=request.user).count(),
    })


def _unassigned_students_matching(query, limit):
    terms = query.split()
    search = (
        Q(user__username__icontains=query)
        | Q(user__first_name__icontains=query)
        | Q(user__last_name__icontains=query)
    )
    if len(terms) > 1:
        search |= (
            Q(
                user__first_name__icontains=terms[0],
                user__last_name__icontains=terms[-1],
            )
            | Q(
                user__first_name__icontains=terms[-1],
                user__last_name__icontains=terms[0],
            )
        )

    return UserProfile.objects.filter(
        role='STUDENT',
        teacher__isnull=True,
    ).filter(search).select_related('user').order_by(
        'user__last_name',
        'user__first_name',
        'user__username',
    )[:limit]


@role_required('TEACHER')
@require_http_methods(['GET', 'POST'])
def teacher_students(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        profile_id = request.POST.get('student_profile_id')

        if action == 'add':
            with transaction.atomic():
                student = get_object_or_404(
                    UserProfile.objects.select_for_update(),
                    pk=profile_id,
                    role='STUDENT',
                    teacher__isnull=True,
                )
                student.teacher = request.user
                student.save(update_fields=('teacher', 'updated_at'))
            messages.success(request, 'The student was added to your class.')
        elif action == 'remove':
            student = get_object_or_404(
                UserProfile,
                pk=profile_id,
                role='STUDENT',
                teacher=request.user,
            )
            student.teacher = None
            student.save(update_fields=('teacher', 'updated_at'))
            messages.success(request, 'The student was removed from your class.')
        else:
            messages.error(request, 'Choose a valid student roster action.')
        return redirect('teacher_students')

    search_form = StudentSearchForm(request.GET or None)
    search_results = UserProfile.objects.none()
    if search_form.is_valid():
        query = search_form.cleaned_data['query'].strip()
        if query:
            search_results = _unassigned_students_matching(query, limit=25)

    students = UserProfile.objects.filter(
        role='STUDENT',
        teacher=request.user,
    ).select_related('user').order_by(
        'user__last_name',
        'user__first_name',
        'user__username',
    )
    return render(request, 'accounts/teacher_students.html', {
        'search_form': search_form,
        'search_results': search_results,
        'students': students,
    })


@role_required('TEACHER')
@require_GET
def teacher_student_suggestions(request):
    search_form = StudentSearchForm({'query': request.GET.get('q', '')})
    if not search_form.is_valid():
        return JsonResponse({'suggestions': [], 'error': 'Search text is too long.'}, status=400)

    query = search_form.cleaned_data['query'].strip()
    suggestions = []
    if query:
        for student in _unassigned_students_matching(query, limit=10):
            name = f'{student.user.first_name} {student.user.last_name}'.strip()
            suggestions.append({
                'value': name or student.user.username,
                'label': f'{name or student.user.username} (@{student.user.username})',
            })
    return JsonResponse({'suggestions': suggestions})


@role_required('TEACHER')
def teacher_activity(request):
    students = list(QuestAttempt.objects.filter(
        quest__creator=request.user,
        learner__profile__role='STUDENT',
        learner__profile__teacher=request.user,
    ).values(
        'learner_id',
        username=F('learner__username'),
        first_name=F('learner__first_name'),
        last_name=F('learner__last_name'),
    ).annotate(
        quests_attempted=Count('quest_id', distinct=True),
        attempt_count=Count('submission_id', distinct=True),
        correct_count=Count('pk', filter=Q(is_correct=True)),
        last_activity=Max('created_at'),
    ).order_by('-last_activity', 'last_name', 'first_name', 'username'))
    submissions_by_learner = {}
    submissions = QuestSubmission.objects.filter(
        quest__creator=request.user,
        learner__profile__role='STUDENT',
        learner__profile__teacher=request.user,
    ).annotate(
        answer_count=Count('answers', distinct=True),
        correct_count=Count(
            'answers',
            filter=Q(answers__is_correct=True),
            distinct=True,
        ),
    ).select_related('quest').order_by('submitted_at', 'pk')
    for submission in submissions:
        submission.star_rating = _star_rating(
            submission.correct_count,
            submission.answer_count,
        )
        submission.star_display = (
            '\u2605' * submission.star_rating
            + '\u2606' * (3 - submission.star_rating)
        )
        submissions_by_learner.setdefault(submission.learner_id, []).append(submission)
    for student in students:
        student['quest_submissions'] = submissions_by_learner.get(student['learner_id'], [])
    return render(request, 'accounts/teacher_activity.html', {
        'students': students,
    })


@login_required
@require_http_methods(['GET', 'POST'])
def profile(request):
    user_profile, _ = UserProfile.objects.get_or_create(user=request.user)

    if request.method == 'POST':
        user_form = UserDetailsForm(request.POST, instance=request.user)
        profile_form = UserProfileForm(
            request.POST,
            request.FILES,
            instance=user_profile,
        )
        user_form_valid = user_form.is_valid()
        profile_form_valid = profile_form.is_valid()
        if user_form_valid and profile_form_valid:
            with transaction.atomic():
                user_form.save()
                profile_form.save()
            messages.success(request, 'Your profile has been updated.')
            return redirect('profile')
        messages.error(request, 'Please correct the errors below.')
    else:
        user_form = UserDetailsForm(instance=request.user)
        profile_form = UserProfileForm(instance=user_profile)

    return render(request, 'accounts/profile.html', {
        'user_form': user_form,
        'profile_form': profile_form,
        'profile': user_profile,
    })


@role_required('TEACHER')
def teacher_quests(request):
    quests = LearningQuest.objects.filter(creator=request.user).annotate(
        question_count=Count('questions', distinct=True),
        submission_count=Count('submissions', distinct=True),
    )
    return render(request, 'accounts/teacher_quests.html', {'quests': quests})


@role_required('TEACHER')
@require_http_methods(['GET', 'POST'])
def quest_create(request):
    quest = LearningQuest(creator=request.user)
    form = LearningQuestForm(request.POST or None, instance=quest)
    question_formset = QuestQuestionFormSet(
        request.POST or None,
        request.FILES or None,
        instance=quest,
        prefix='stories',
    )
    if request.method == 'POST':
        form_is_valid = form.is_valid()
        formset_is_valid = question_formset.is_valid()
        if form_is_valid and formset_is_valid:
            with transaction.atomic():
                quest = form.save()
                _save_question_formset(question_formset)
            messages.success(request, 'Your learning quest has been created.')
            return redirect('teacher_quests')
    return render(request, 'accounts/quest_form.html', {
        'form': form,
        'question_formset': question_formset,
        'page_title': 'Create a learning quest',
    })


@role_required('TEACHER')
@require_http_methods(['GET', 'POST'])
def quest_edit(request, quest_id):
    quest = get_object_or_404(LearningQuest, pk=quest_id, creator=request.user)
    form = LearningQuestForm(request.POST or None, instance=quest)
    question_formset = QuestQuestionFormSet(
        request.POST or None,
        request.FILES or None,
        instance=quest,
        prefix='stories',
    )
    if request.method == 'POST':
        form_is_valid = form.is_valid()
        formset_is_valid = question_formset.is_valid()
        if form_is_valid and formset_is_valid:
            with transaction.atomic():
                form.save()
                _save_question_formset(question_formset)
            messages.success(request, 'Your learning quest has been updated.')
            return redirect('teacher_quests')
    return render(request, 'accounts/quest_form.html', {
        'form': form,
        'question_formset': question_formset,
        'page_title': 'Edit learning quest',
        'quest': quest,
    })


@role_required('TEACHER')
@require_http_methods(['GET', 'POST'])
def quest_delete(request, quest_id):
    quest = get_object_or_404(LearningQuest, pk=quest_id, creator=request.user)
    if request.method == 'POST':
        quest.delete()
        messages.success(request, 'The learning quest has been deleted.')
        return redirect('teacher_quests')
    return render(request, 'accounts/quest_delete.html', {'quest': quest})


@role_required('TEACHER')
def quest_results(request, quest_id):
    quest = get_object_or_404(LearningQuest, pk=quest_id, creator=request.user)
    submissions = quest.submissions.filter(
        learner__profile__teacher=request.user,
        learner__profile__role='STUDENT',
    ).annotate(
        answer_count=Count('answers', distinct=True),
        correct_count=Count(
            'answers',
            filter=Q(answers__is_correct=True),
            distinct=True,
        ),
    ).select_related('learner').prefetch_related(
        Prefetch(
            'answers',
            queryset=QuestAttempt.objects.select_related('question').order_by(
                'question__position',
                'pk',
            ),
        ),
    )
    return render(request, 'accounts/quest_results.html', {
        'quest': quest,
        'submissions': submissions,
    })


@role_required('STUDENT')
def student_quests(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    quests = LearningQuest.objects.filter(
        is_published=True,
        creator_id=profile.teacher_id,
    )
    if profile.grade_level:
        quests = quests.filter(grade_level=profile.grade_level)
    quests = list(quests.prefetch_related('questions'))
    latest_submissions = {}
    submission_counts = {}
    for submission in QuestSubmission.objects.filter(
        learner=request.user,
        quest__in=quests,
    ).order_by('-submitted_at', '-pk'):
        latest_submissions.setdefault(submission.quest_id, submission)
        submission_counts[submission.quest_id] = submission_counts.get(submission.quest_id, 0) + 1
    for quest in quests:
        quest.user_submission = latest_submissions.get(quest.pk)
        quest.attempt_count = submission_counts.get(quest.pk, 0)
        quest.attempts_exhausted = (
            quest.max_attempts > 0 and quest.attempt_count >= quest.max_attempts
        )
        quest.attempts_remaining = (
            max(quest.max_attempts - quest.attempt_count, 0)
            if quest.max_attempts > 0
            else None
        )
        questions = list(quest.questions.all())
        quest.question_count = len(questions)
        quest.question_preview = questions[0].question if questions else ''
    return render(request, 'accounts/student_quests.html', {
        'quests': quests,
        'grade_level': profile.grade_level,
    })


@role_required('STUDENT')
@require_http_methods(['GET', 'POST'])
def quest_play(request, quest_id):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    quests = LearningQuest.objects.filter(
        pk=quest_id,
        is_published=True,
        creator_id=profile.teacher_id,
    )
    if profile.grade_level:
        quests = quests.filter(grade_level=profile.grade_level)
    quest = get_object_or_404(quests)
    questions = list(quest.questions.all())
    attempt_count = QuestSubmission.objects.filter(
        learner=request.user,
        quest=quest,
    ).count()
    attempts_exhausted = (
        quest.max_attempts > 0 and attempt_count >= quest.max_attempts
    )
    attempts_remaining = (
        max(quest.max_attempts - attempt_count, 0)
        if quest.max_attempts > 0
        else None
    )
    form = QuestSubmissionForm(
        request.POST if request.method == 'POST' else None,
        questions=questions,
    )
    for question in questions:
        question.answer_field = form.question_fields[question.pk]

    if request.method == 'POST':
        if attempts_exhausted:
            messages.error(
                request,
                'You have reached the maximum number of attempts for this quest.',
            )
            return redirect('quest_play', quest_id=quest.pk)
        if form.is_valid():
            with transaction.atomic():
                submission = QuestSubmission.objects.create(
                    learner=request.user,
                    quest=quest,
                )
                for question in questions:
                    selected_answer = form.cleaned_data[f'question_{question.pk}']
                    QuestAttempt.objects.create(
                        learner=request.user,
                        quest=quest,
                        question=question,
                        submission=submission,
                        selected_answer=selected_answer,
                        is_correct=selected_answer == question.correct_answer,
                    )
            messages.success(
                request,
                'Your answers were submitted. Your teacher can review your work.',
            )
            return redirect('quest_play', quest_id=quest.pk)

    return render(request, 'accounts/quest_play.html', {
        'quest': quest,
        'questions': questions,
        'form': form,
        'attempt_count': attempt_count,
        'attempts_remaining': attempts_remaining,
        'attempts_exhausted': attempts_exhausted,
    })


@role_required('STUDENT')
def student_progress(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    submissions = QuestSubmission.objects.filter(
        learner=request.user,
        quest__is_published=True,
        quest__creator_id=profile.teacher_id,
    ).annotate(
        answer_count=Count('answers', distinct=True),
        correct_count=Count(
            'answers',
            filter=Q(answers__is_correct=True),
            distinct=True,
        ),
    ).select_related('quest').order_by('submitted_at', 'pk')
    for submission in submissions:
        submission.star_rating = _star_rating(
            submission.correct_count,
            submission.answer_count,
        )
        submission.star_display = (
            '\u2605' * submission.star_rating
            + '\u2606' * (3 - submission.star_rating)
        )
    return render(request, 'accounts/student_progress.html', {
        'submissions': submissions,
    })


def _star_rating(correct_count, answer_count):
    if answer_count <= 0 or correct_count <= 0:
        return 0
    if correct_count == answer_count:
        return 3
    if correct_count * 2 >= answer_count:
        return 2
    return 1


def _save_question_formset(question_formset):
    question_formset.save(commit=False)
    for deleted_obj in question_formset.deleted_objects:
        deleted_obj.delete()
    deleted_forms = set(question_formset.deleted_forms)
    position = 1
    for form in question_formset.forms:
        if form in deleted_forms:
            continue
        question = form.save(commit=False)
        if not form.has_changed() and question.position == position:
            position += 1
            continue
        question.position = position
        question.save()
        position += 1
    question_formset.save_m2m()
