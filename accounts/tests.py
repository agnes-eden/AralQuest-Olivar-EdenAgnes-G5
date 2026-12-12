from io import BytesIO
from tempfile import TemporaryDirectory

from PIL import Image
from django.test import TestCase, override_settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import include, path, reverse

from .models import (
    LearningQuest,
    QuestAttempt,
    QuestQuestion,
    QuestSubmission,
    UserProfile,
)
from .views import _star_rating, server_error


User = get_user_model()


def _test_only_server_error(request):
    raise RuntimeError('Test-only error')


urlpatterns = [
    path('', include('accounts.urls')),
    path('__test-error__/', _test_only_server_error),
]


class AccountFeatureTests(TestCase):
    def registration_data(self, **overrides):
        data = {
            'username': 'aralquest_student',
            'email': 'student@example.com',
            'first_name': 'Aral',
            'last_name': 'Student',
            'password1': 'Safe-Test-Password-519!',
            'password2': 'Safe-Test-Password-519!',
        }
        data.update(overrides)
        return data

    def create_user(self, username, email, role='STUDENT', password='Safe-Test-Password-519!'):
        user = User.objects.create_user(username=username, email=email, password=password)
        UserProfile.objects.create(user=user, role=role)
        return user

    def test_registration_creates_student_with_hashed_password(self):
        response = self.client.post(reverse('register'), self.registration_data())

        self.assertRedirects(response, reverse('login'))
        user = User.objects.get(username='aralquest_student')
        self.assertTrue(user.check_password('Safe-Test-Password-519!'))
        self.assertFalse(user.password == 'Safe-Test-Password-519!')
        self.assertEqual(user.profile.role, 'STUDENT')

    def test_registration_rejects_duplicate_email_case_insensitively(self):
        self.create_user('existing', 'student@example.com')

        response = self.client.post(
            reverse('register'),
            self.registration_data(email='STUDENT@example.com'),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'An account with that email already exists.')
        self.assertEqual(User.objects.count(), 1)

    def test_registration_rejects_mismatched_passwords(self):
        response = self.client.post(
            reverse('register'),
            self.registration_data(password2='Different-Password-519!'),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), 0)

    def test_login_redirects_by_role_and_logout_ends_session(self):
        user = self.create_user('teacher', 'teacher@example.com', role='TEACHER')

        response = self.client.post(reverse('login'), {
            'username': user.username,
            'password': 'Safe-Test-Password-519!',
        })

        self.assertRedirects(
            response,
            reverse('dashboard_redirect'),
            fetch_redirect_response=False,
        )
        self.assertRedirects(
            self.client.get(reverse('dashboard_redirect')),
            reverse('teacher_dashboard'),
            fetch_redirect_response=False,
        )
        self.assertEqual(self.client.get(reverse('teacher_dashboard')).status_code, 200)

        response = self.client.post(reverse('logout'))

        self.assertRedirects(response, reverse('login'))
        self.assertRedirects(
            self.client.get(reverse('teacher_dashboard')),
            f'{reverse("login")}?next={reverse("teacher_dashboard")}',
            fetch_redirect_response=False,
        )

    def test_user_cannot_open_another_role_dashboard(self):
        user = self.create_user('student', 'student@example.com')
        self.client.force_login(user)

        response = self.client.get(reverse('teacher_dashboard'), follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'accounts/student_dashboard.html')

    def test_invalid_login_shows_an_error(self):
        response = self.client.post(reverse('login'), {
            'username': 'nobody',
            'password': 'wrong-password',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Please enter a correct username and password.')

    def test_profile_updates_only_the_logged_in_users_data(self):
        user = self.create_user('student', 'student@example.com')
        other_user = self.create_user('other', 'other@example.com')
        self.client.force_login(user)

        response = self.client.post(reverse('profile'), {
            'first_name': 'Updated',
            'last_name': 'Student',
            'email': 'student@example.com',
            'grade_level': '4',
            'school_name': 'AralQuest School',
        })

        self.assertRedirects(response, reverse('profile'))
        user.refresh_from_db()
        other_user.refresh_from_db()
        self.assertEqual(user.first_name, 'Updated')
        self.assertEqual(user.profile.grade_level, 4)
        self.assertEqual(other_user.first_name, '')


class LearningQuestTests(TestCase):
    def create_user(self, username, role):
        user = User.objects.create_user(
            username=username,
            email=f'{username}@example.com',
            password='Safe-Test-Password-519!',
        )
        UserProfile.objects.create(user=user, role=role, grade_level=3)
        return user

    def create_quest(self, creator, **overrides):
        quest_data = {
            'title': 'The Number Trail',
            'subject': 'MATH',
            'grade_level': 3,
        }
        question_data = {
            'story': '',
            'question': 'What is 2 + 3?',
            'choice_a': '4',
            'choice_b': '5',
            'choice_c': '6',
            'choice_d': '7',
            'correct_answer': 'B',
        }
        question_fields = set(question_data)
        for field, value in overrides.items():
            if field in question_fields:
                question_data[field] = value
            else:
                quest_data[field] = value
        quest = LearningQuest.objects.create(creator=creator, **quest_data)
        QuestQuestion.objects.create(
            quest=quest,
            position=1,
            **question_data,
        )
        return quest

    def create_attempt(self, learner, quest, selected_answer, is_correct, question=None):
        question = question or quest.questions.first()
        submission = QuestSubmission.objects.create(learner=learner, quest=quest)
        return QuestAttempt.objects.create(
            learner=learner,
            quest=quest,
            question=question,
            submission=submission,
            selected_answer=selected_answer,
            is_correct=is_correct,
        )

    def quest_form_data(self, stories=None, **overrides):
        if stories is None:
            stories = [{
                'story': '',
                'question': 'What is 2 + 3?',
                'choice_a': '4',
                'choice_b': '5',
                'choice_c': '6',
                'choice_d': '7',
                'correct_answer': 'B',
            }]
        data = {
            'title': 'The Number Trail',
            'subject': 'MATH',
            'grade_level': 3,
            'max_attempts': '0',
            'stories-TOTAL_FORMS': str(len(stories)),
            'stories-INITIAL_FORMS': '0',
            'stories-MIN_NUM_FORMS': '1',
            'stories-MAX_NUM_FORMS': '1000',
        }
        for index, story in enumerate(stories):
            for field, value in story.items():
                data[f'stories-{index}-{field}'] = value
        data.update(overrides)
        return data

    def assign_student(self, student, teacher):
        student.profile.teacher = teacher
        student.profile.save(update_fields=('teacher',))

    def test_star_rating_score_thresholds(self):
        cases = (
            (0, 0, 0),
            (0, 5, 0),
            (1, 5, 1),
            (2, 5, 1),
            (3, 5, 2),
            (4, 5, 2),
            (5, 5, 3),
            (1, 2, 2),
            (2, 4, 2),
        )

        for correct_count, answer_count, expected_stars in cases:
            with self.subTest(correct_count=correct_count, answer_count=answer_count):
                self.assertEqual(
                    _star_rating(correct_count, answer_count),
                    expected_stars,
                )

    def test_student_progress_displays_score_and_stars(self):
        teacher = self.create_user('score_teacher', 'TEACHER')
        learner = self.create_user('score_learner', 'STUDENT')
        self.assign_student(learner, teacher)
        quest = self.create_quest(teacher, is_published=True)
        question = quest.questions.first()
        submission = QuestSubmission.objects.create(learner=learner, quest=quest)
        QuestAttempt.objects.create(
            learner=learner,
            quest=quest,
            question=question,
            submission=submission,
            selected_answer=question.correct_answer,
            is_correct=True,
        )
        self.client.force_login(learner)

        response = self.client.get(reverse('student_progress'))

        self.assertContains(response, 'Score: 1 of 1 correct')
        self.assertContains(response, 'aria-label="3 out of 3 stars"')
        self.assertContains(response, '★★★')

    def test_database_rejects_invalid_quest_and_question_values(self):
        teacher = self.create_user('constraint_teacher', 'TEACHER')
        invalid_values = (
            {'subject': 'SCIENCE'},
            {'grade_level': 5},
            {'correct_answer': 'Z'},
        )

        for overrides in invalid_values:
            with self.subTest(overrides=overrides):
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        self.create_quest(teacher, **overrides)

    def test_database_rejects_invalid_attempt_answer(self):
        teacher = self.create_user('attempt_constraint_teacher', 'TEACHER')
        learner = self.create_user('attempt_constraint_learner', 'STUDENT')
        quest = self.create_quest(teacher)
        question = quest.questions.first()
        submission = QuestSubmission.objects.create(learner=learner, quest=quest)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                QuestAttempt.objects.create(
                    learner=learner,
                    quest=quest,
                    question=question,
                    submission=submission,
                    selected_answer='Z',
                    is_correct=False,
                )

    def test_teacher_can_create_edit_view_results_and_delete_own_quest(self):
        teacher = self.create_user('teacher', 'TEACHER')
        learner = self.create_user('learner', 'STUDENT')
        self.assign_student(learner, teacher)
        self.client.force_login(teacher)

        story = {
            'story': 'A student has two apples.',
            'question': 'What is 2 + 3?',
            'choice_a': '4',
            'choice_b': '5',
            'choice_c': '6',
            'choice_d': '7',
            'correct_answer': 'B',
        }
        response = self.client.post(
            reverse('quest_create'),
            self.quest_form_data(stories=[story]),
        )
        self.assertRedirects(response, reverse('teacher_quests'))
        quest = LearningQuest.objects.get(title='The Number Trail')
        self.assertEqual(quest.creator, teacher)
        self.assertEqual(quest.questions.count(), 1)
        self.assertEqual(quest.questions.first().story, story['story'])

        self.create_attempt(learner, quest, selected_answer='B', is_correct=True)
        self.assertContains(
            self.client.get(reverse('quest_results', args=[quest.pk])),
            learner.username,
        )

        updated_story = {**story, 'story': 'A learner has five apples.'}
        response = self.client.post(
            reverse('quest_edit', args=[quest.pk]),
            self.quest_form_data(
                stories=[updated_story],
                title='Addition Trail',
                **{
                    'stories-INITIAL_FORMS': '1',
                    'stories-0-id': str(quest.questions.first().pk),
                },
            ),
        )
        self.assertRedirects(response, reverse('teacher_quests'))
        quest.refresh_from_db()
        self.assertEqual(quest.title, 'Addition Trail')
        self.assertEqual(quest.questions.first().story, updated_story['story'])

        response = self.client.post(reverse('quest_delete', args=[quest.pk]))
        self.assertRedirects(response, reverse('teacher_quests'))
        self.assertFalse(LearningQuest.objects.filter(pk=quest.pk).exists())

    def test_teacher_can_create_multiple_story_sets_with_an_image(self):
        teacher = self.create_user('story_teacher', 'TEACHER')
        self.client.force_login(teacher)
        stories = [
            {
                'story': 'April found a basket of apples.',
                'question': 'How many apples are there?',
                'choice_a': '3',
                'choice_b': '4',
                'choice_c': '5',
                'choice_d': '6',
                'correct_answer': 'B',
            },
            {
                'story': 'She gave one apple to her friend.',
                'question': 'How many apples remain?',
                'choice_a': '2',
                'choice_b': '3',
                'choice_c': '4',
                'choice_d': '5',
                'correct_answer': 'C',
            },
        ]
        image_buffer = BytesIO()
        Image.new('RGB', (1, 1), color='white').save(image_buffer, format='PNG')
        uploaded_image = SimpleUploadedFile(
            'apples.png',
            image_buffer.getvalue(),
            content_type='image/png',
        )

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse('quest_create'),
                    self.quest_form_data(stories=stories, **{
                        'stories-0-image': uploaded_image,
                    }),
                )

                self.assertRedirects(response, reverse('teacher_quests'))
                quest = LearningQuest.objects.get(title='The Number Trail')
                questions = list(quest.questions.all())

                self.assertEqual(len(questions), 2)
                self.assertEqual([question.position for question in questions], [1, 2])
                self.assertEqual(
                    [question.story for question in questions],
                    [story['story'] for story in stories],
                )
                self.assertTrue(questions[0].image.name.startswith('quest_stories/'))

    def test_student_submits_all_questions_without_seeing_correctness(self):
        teacher = self.create_user('story_teacher', 'TEACHER')
        learner = self.create_user('story_learner', 'STUDENT')
        self.assign_student(learner, teacher)
        quest = self.create_quest(teacher)
        first_question = quest.questions.first()
        second_question = QuestQuestion.objects.create(
            quest=quest,
            position=2,
            story='There are five birds. Two fly away.',
            question='How many birds remain?',
            choice_a='2',
            choice_b='3',
            choice_c='4',
            choice_d='5',
            correct_answer='B',
        )
        self.client.force_login(learner)

        response = self.client.get(reverse('quest_play', args=[quest.pk]))

        self.assertContains(response, first_question.question)
        self.assertContains(response, second_question.story)
        self.assertContains(response, second_question.question)

        response = self.client.post(
            reverse('quest_play', args=[quest.pk]),
            {
                f'question_{first_question.pk}': 'B',
                f'question_{second_question.pk}': 'A',
            },
            follow=True,
        )

        self.assertContains(response, 'Your answers were submitted.')
        self.assertNotContains(response, 'Correct!')
        self.assertNotContains(response, 'Wrong')
        submission = QuestSubmission.objects.get(learner=learner, quest=quest)
        answers = list(submission.answers.order_by('question__position'))
        self.assertEqual(len(answers), 2)
        self.assertEqual([answer.is_correct for answer in answers], [True, False])

        self.client.force_login(teacher)
        results_response = self.client.get(reverse('quest_results', args=[quest.pk]))
        self.assertContains(results_response, '1 of 2 correct')
        self.assertContains(results_response, 'Needs review')
        self.assertContains(results_response, second_question.question)

    def test_student_must_answer_every_story_question_in_one_submission(self):
        teacher = self.create_user('story_teacher', 'TEACHER')
        learner = self.create_user('story_learner', 'STUDENT')
        self.assign_student(learner, teacher)
        quest = self.create_quest(teacher)
        first_question = quest.questions.first()
        second_question = QuestQuestion.objects.create(
            quest=quest,
            position=2,
            question='What is 4 + 1?',
            choice_a='4',
            choice_b='5',
            choice_c='6',
            choice_d='7',
            correct_answer='B',
        )
        self.client.force_login(learner)

        response = self.client.post(
            reverse('quest_play', args=[quest.pk]),
            {f'question_{first_question.pk}': 'B'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'This field is required.')
        self.assertFalse(QuestSubmission.objects.exists())
        self.assertFalse(QuestAttempt.objects.exists())

    def test_teacher_activity_summarizes_students_on_only_their_quests(self):
        teacher = self.create_user('teacher', 'TEACHER')
        other_teacher = self.create_user('other_teacher', 'TEACHER')
        learner = self.create_user('learner', 'STUDENT')
        other_learner = self.create_user('other_learner', 'STUDENT')
        self.assign_student(learner, teacher)
        first_quest = self.create_quest(teacher)
        second_quest = self.create_quest(
            teacher,
            title='A Reading Quest',
            subject='READING',
        )
        other_quest = self.create_quest(other_teacher, title='Another Teacher Quest')

        self.create_attempt(learner, first_quest, 'B', True)
        self.create_attempt(learner, second_quest, 'A', False)
        self.create_attempt(other_learner, other_quest, 'B', True)
        self.client.force_login(teacher)

        response = self.client.get(reverse('teacher_activity'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, learner.username)
        self.assertNotContains(response, other_learner.username)
        activity = response.context['students'][0]
        self.assertEqual(activity['quests_attempted'], 2)
        self.assertEqual(activity['attempt_count'], 2)
        self.assertEqual(activity['correct_count'], 1)
        self.assertEqual(
            [submission.star_rating for submission in activity['quest_submissions']],
            [3, 0],
        )
        self.assertContains(response, '3 out of 3 stars')
        self.assertContains(response, '0 out of 3 stars')

    def test_student_cannot_view_teacher_activity(self):
        learner = self.create_user('learner', 'STUDENT')
        self.client.force_login(learner)

        response = self.client.get(reverse('teacher_activity'))

        self.assertEqual(response.status_code, 302)

    def test_student_quests_requires_login(self):
        url = reverse('student_quests')
        response = self.client.get(url)
        self.assertRedirects(
            response,
            f'{reverse("login")}?next={url}',
            fetch_redirect_response=False,
        )

    @override_settings(DEBUG=False)
    def test_unknown_url_uses_custom_404_page(self):
        response = self.client.get('/this-page-does-not-exist/')

        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, '404.html')
        self.assertContains(response, 'We could not find that page.', status_code=404)

    def test_server_error_page_shows_generic_message_without_traceback(self):
        from django.test import RequestFactory

        response = server_error(RequestFactory().get('/'))

        self.assertEqual(response.status_code, 500)
        self.assertContains(
            response,
            'We could not complete your request.',
            status_code=500,
        )
        self.assertNotContains(response, 'Traceback', status_code=500)

    def test_invalid_quest_ids_return_404(self):
        teacher = self.create_user('teacher', 'TEACHER')
        learner = self.create_user('learner', 'STUDENT')
        self.client.force_login(teacher)

        for route_name in ('quest_edit', 'quest_delete', 'quest_results'):
            response = self.client.get(reverse(route_name, args=[999999]))
            self.assertEqual(response.status_code, 404)

        self.client.force_login(learner)
        response = self.client.get(reverse('quest_play', args=[999999]))
        self.assertEqual(response.status_code, 404)

    def test_student_answer_history_keeps_each_attempt(self):
        teacher = self.create_user('teacher', 'TEACHER')
        learner = self.create_user('learner', 'STUDENT')
        self.assign_student(learner, teacher)
        quest = self.create_quest(teacher)
        self.client.force_login(learner)

        question = quest.questions.first()
        first_response = self.client.post(
            reverse('quest_play', args=[quest.pk]),
            {f'question_{question.pk}': 'A'},
            follow=True,
        )
        self.assertContains(first_response, 'Your answers were submitted.')
        self.assertNotContains(first_response, 'Correct!')
        self.assertNotContains(first_response, 'Wrong')

        self.client.post(
            reverse('quest_play', args=[quest.pk]),
            {f'question_{question.pk}': 'B'},
        )
        submissions = QuestSubmission.objects.filter(
            learner=learner,
            quest=quest,
        ).order_by('submitted_at', 'pk')
        self.assertEqual(submissions.count(), 2)
        attempts = QuestAttempt.objects.filter(
            learner=learner,
            quest=quest,
        ).order_by('submission__submitted_at', 'submission_id')
        self.assertEqual(attempts.count(), 2)
        self.assertEqual(
            list(attempts.values_list('selected_answer', flat=True)),
            ['A', 'B'],
        )
        self.assertEqual(
            list(attempts.values_list('is_correct', flat=True)),
            [False, True],
        )
        progress_response = self.client.get(reverse('student_progress'))
        self.assertContains(progress_response, 'Attempt 1')
        self.assertContains(progress_response, 'Attempt 2')
        self.assertNotContains(progress_response, 'Correct ·')

    def test_roles_and_ownership_are_enforced(self):
        teacher = self.create_user('teacher', 'TEACHER')
        other_teacher = self.create_user('other_teacher', 'TEACHER')
        learner = self.create_user('learner', 'STUDENT')
        self.assign_student(learner, teacher)
        quest = self.create_quest(teacher)

        self.client.force_login(learner)
        self.assertEqual(self.client.get(reverse('teacher_quests')).status_code, 302)
        self.assertEqual(self.client.get(reverse('quest_play', args=[quest.pk])).status_code, 200)

        self.client.force_login(other_teacher)
        self.assertEqual(self.client.get(reverse('quest_edit', args=[quest.pk])).status_code, 404)
        response = self.client.post(reverse('quest_delete', args=[quest.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(LearningQuest.objects.filter(pk=quest.pk).exists())

    def test_invalid_answer_is_not_saved(self):
        teacher = self.create_user('teacher', 'TEACHER')
        learner = self.create_user('learner', 'STUDENT')
        self.assign_student(learner, teacher)
        quest = self.create_quest(teacher)
        self.client.force_login(learner)

        question = quest.questions.first()
        response = self.client.post(
            reverse('quest_play', args=[quest.pk]),
            {f'question_{question.pk}': 'Z'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Select a valid choice')
        self.assertFalse(QuestAttempt.objects.exists())
        self.assertFalse(QuestSubmission.objects.exists())

    def test_teacher_cannot_create_quest_with_duplicate_answer_choices(self):
        teacher = self.create_user('teacher', 'TEACHER')
        self.client.force_login(teacher)

        duplicate_choices = {
            'story': '',
            'question': 'What is 2 + 3?',
            'choice_a': '5',
            'choice_b': '5',
            'choice_c': '6',
            'choice_d': '7',
            'correct_answer': 'A',
        }
        response = self.client.post(
            reverse('quest_create'),
            self.quest_form_data(stories=[duplicate_choices]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Each answer choice must be different.')
        self.assertFalse(LearningQuest.objects.exists())

    def test_student_sees_only_matching_published_quests_and_own_progress(self):
        teacher = self.create_user('teacher', 'TEACHER')
        learner = self.create_user('learner', 'STUDENT')
        other_learner = self.create_user('other_learner', 'STUDENT')
        self.assign_student(learner, teacher)
        grade_three_quest = self.create_quest(teacher)
        grade_four_quest = self.create_quest(
            teacher,
            title='A Grade Four Quest',
            grade_level=4,
        )
        unpublished_quest = self.create_quest(
            teacher,
            title='A Draft Quest',
            is_published=False,
        )
        self.create_attempt(other_learner, grade_three_quest, 'B', True)
        self.client.force_login(learner)

        quests_response = self.client.get(reverse('student_quests'))
        self.assertContains(quests_response, grade_three_quest.title)
        self.assertNotContains(quests_response, grade_four_quest.title)
        self.assertNotContains(quests_response, unpublished_quest.title)
        progress_response = self.client.get(reverse('student_progress'))
        self.assertNotContains(progress_response, grade_three_quest.title)

    def test_student_can_only_access_assigned_teachers_quests(self):
        teacher = self.create_user('teacher', 'TEACHER')
        other_teacher = self.create_user('other_teacher', 'TEACHER')
        learner = self.create_user('learner', 'STUDENT')
        assigned_quest = self.create_quest(teacher)
        other_quest = self.create_quest(other_teacher, title='Another Teacher Quest')
        self.assign_student(learner, teacher)
        self.client.force_login(learner)

        quests_response = self.client.get(reverse('student_quests'))
        self.assertContains(quests_response, assigned_quest.title)
        self.assertNotContains(quests_response, other_quest.title)
        self.assertEqual(
            self.client.get(reverse('quest_play', args=[other_quest.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse('quest_play', args=[assigned_quest.pk])).status_code,
            200,
        )

    def test_removing_student_revokes_quest_access_but_keeps_attempts(self):
        teacher = self.create_user('teacher', 'TEACHER')
        learner = self.create_user('learner', 'STUDENT')
        self.assign_student(learner, teacher)
        quest = self.create_quest(teacher)
        attempt = self.create_attempt(learner, quest, 'B', True)
        self.client.force_login(teacher)

        response = self.client.post(reverse('teacher_students'), {
            'action': 'remove',
            'student_profile_id': learner.profile.pk,
        })

        self.assertRedirects(response, reverse('teacher_students'))
        learner.profile.refresh_from_db()
        self.assertIsNone(learner.profile.teacher)
        self.assertTrue(QuestAttempt.objects.filter(pk=attempt.pk).exists())
        self.client.force_login(learner)
        self.assertEqual(
            self.client.get(reverse('quest_play', args=[quest.pk])).status_code,
            404,
        )

    def test_database_media_serves_uploaded_story_image_and_avatar(self):
        teacher = self.create_user('media_teacher', 'TEACHER')
        self.client.force_login(teacher)

        story_buf = BytesIO()
        Image.new('RGB', (2, 2), color='blue').save(story_buf, format='PNG')
        story_img = SimpleUploadedFile('story.png', story_buf.getvalue(), content_type='image/png')

        avatar_buf = BytesIO()
        Image.new('RGB', (2, 2), color='green').save(avatar_buf, format='PNG')
        avatar_img = SimpleUploadedFile('avatar.png', avatar_buf.getvalue(), content_type='image/png')

        self.client.post(reverse('quest_create'), self.quest_form_data(**{
            'stories-0-image': story_img,
        }))
        question = QuestQuestion.objects.get(quest__title='The Number Trail')
        story_response = self.client.get(question.image.url)
        self.assertEqual(story_response.status_code, 200)
        self.assertEqual(story_response.content, story_buf.getvalue())

        self.client.post(reverse('profile'), {
            'first_name': 'Media',
            'last_name': 'Teacher',
            'email': teacher.email,
            'grade_level': '',
            'school_name': 'AralQuest School',
            'avatar': avatar_img,
        })
        teacher.profile.refresh_from_db()
        avatar_response = self.client.get(teacher.profile.avatar.url)
        self.assertEqual(avatar_response.status_code, 200)
        self.assertEqual(avatar_response.content, avatar_buf.getvalue())

    def test_quest_form_excludes_is_published_and_enforces_max_attempts(self):
        teacher = self.create_user('limit_teacher', 'TEACHER')
        learner = self.create_user('limit_learner', 'STUDENT')
        self.assign_student(learner, teacher)
        self.client.force_login(teacher)

        create_page = self.client.get(reverse('quest_create'))
        self.assertNotContains(create_page, 'id_is_published')
        self.assertContains(create_page, 'id_max_attempts')

        self.client.post(
            reverse('quest_create'),
            self.quest_form_data(title='Limited Quest', max_attempts='1'),
        )
        quest = LearningQuest.objects.get(title='Limited Quest')
        self.assertTrue(quest.is_published)
        self.assertEqual(quest.max_attempts, 1)
        question = quest.questions.first()

        self.client.force_login(learner)
        first_submit = self.client.post(
            reverse('quest_play', args=[quest.pk]),
            {f'question_{question.pk}': 'B'},
        )
        self.assertRedirects(first_submit, reverse('quest_play', args=[quest.pk]))
        self.assertEqual(QuestSubmission.objects.filter(learner=learner, quest=quest).count(), 1)

        blocked_page = self.client.get(reverse('quest_play', args=[quest.pk]))
        self.assertContains(blocked_page, 'maximum number of attempts')
        second_submit = self.client.post(
            reverse('quest_play', args=[quest.pk]),
            {f'question_{question.pk}': 'A'},
        )
        self.assertRedirects(second_submit, reverse('quest_play', args=[quest.pk]))
        self.assertEqual(QuestSubmission.objects.filter(learner=learner, quest=quest).count(), 1)

    def test_quest_edit_can_delete_story_and_renumber_positions(self):
        teacher = self.create_user('edit_teacher', 'TEACHER')
        self.client.force_login(teacher)
        stories = [
            {
                'story': 'Story one',
                'question': 'Question one?',
                'choice_a': '1',
                'choice_b': '2',
                'choice_c': '3',
                'choice_d': '4',
                'correct_answer': 'A',
            },
            {
                'story': 'Story two',
                'question': 'Question two?',
                'choice_a': '5',
                'choice_b': '6',
                'choice_c': '7',
                'choice_d': '8',
                'correct_answer': 'B',
            },
        ]
        self.client.post(reverse('quest_create'), self.quest_form_data(stories=stories))
        quest = LearningQuest.objects.get(title='The Number Trail')
        q1, q2 = list(quest.questions.all())

        response = self.client.post(reverse('quest_edit', args=[quest.pk]), {
            'title': quest.title,
            'subject': quest.subject,
            'grade_level': quest.grade_level,
            'max_attempts': '0',
            'stories-TOTAL_FORMS': '2',
            'stories-INITIAL_FORMS': '2',
            'stories-MIN_NUM_FORMS': '1',
            'stories-MAX_NUM_FORMS': '1000',
            'stories-0-id': str(q1.pk),
            'stories-0-quest': str(quest.pk),
            'stories-0-story': q1.story,
            'stories-0-question': q1.question,
            'stories-0-choice_a': q1.choice_a,
            'stories-0-choice_b': q1.choice_b,
            'stories-0-choice_c': q1.choice_c,
            'stories-0-choice_d': q1.choice_d,
            'stories-0-correct_answer': q1.correct_answer,
            'stories-0-DELETE': 'on',
            'stories-1-id': str(q2.pk),
            'stories-1-quest': str(quest.pk),
            'stories-1-story': q2.story,
            'stories-1-question': q2.question,
            'stories-1-choice_a': q2.choice_a,
            'stories-1-choice_b': q2.choice_b,
            'stories-1-choice_c': q2.choice_c,
            'stories-1-choice_d': q2.choice_d,
            'stories-1-correct_answer': q2.correct_answer,
        })
        self.assertRedirects(response, reverse('teacher_quests'))
        remaining = list(quest.questions.all())
        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0].pk, q2.pk)
        self.assertEqual(remaining[0].position, 1)


class TeacherRosterTests(TestCase):
    def create_user(self, username, role='STUDENT'):
        user = User.objects.create_user(
            username=username,
            email=f'{username}@example.com',
            password='Safe-Test-Password-519!',
        )
        UserProfile.objects.create(user=user, role=role, grade_level=3)
        return user

    def test_teacher_can_search_add_and_remove_unassigned_students(self):
        teacher = self.create_user('teacher', 'TEACHER')
        student = self.create_user('learner')
        self.client.force_login(teacher)

        response = self.client.get(
            reverse('teacher_students'),
            {'query': student.username},
        )
        self.assertContains(response, student.username)
        self.assertContains(response, 'list="student-suggestions"')
        self.assertContains(response, 'accounts/student_search.js')

        response = self.client.post(reverse('teacher_students'), {
            'action': 'add',
            'student_profile_id': student.profile.pk,
        })
        self.assertRedirects(response, reverse('teacher_students'))
        student.profile.refresh_from_db()
        self.assertEqual(student.profile.teacher, teacher)

        response = self.client.get(
            reverse('teacher_students'),
            {'query': student.username},
        )
        self.assertEqual(len(response.context['search_results']), 0)
        self.assertContains(response, 'No unassigned students matched your search.')

        response = self.client.post(reverse('teacher_students'), {
            'action': 'remove',
            'student_profile_id': student.profile.pk,
        })
        self.assertRedirects(response, reverse('teacher_students'))
        student.profile.refresh_from_db()
        self.assertIsNone(student.profile.teacher)

    def test_teacher_cannot_add_assigned_student_or_remove_another_teachers_student(self):
        teacher = self.create_user('teacher', 'TEACHER')
        other_teacher = self.create_user('other_teacher', 'TEACHER')
        student = self.create_user('learner')
        student.profile.teacher = other_teacher
        student.profile.save(update_fields=('teacher',))
        self.client.force_login(teacher)

        response = self.client.post(reverse('teacher_students'), {
            'action': 'add',
            'student_profile_id': student.profile.pk,
        })
        self.assertEqual(response.status_code, 404)

        response = self.client.post(reverse('teacher_students'), {
            'action': 'remove',
            'student_profile_id': student.profile.pk,
        })
        self.assertEqual(response.status_code, 404)
        student.profile.refresh_from_db()
        self.assertEqual(student.profile.teacher, other_teacher)

    def test_teacher_search_suggestions_match_names_and_exclude_assigned_students(self):
        teacher = self.create_user('teacher', 'TEACHER')
        available_student = self.create_user('april_student')
        available_student.first_name = 'April'
        available_student.last_name = 'Garcia'
        available_student.save(update_fields=('first_name', 'last_name'))
        assigned_student = self.create_user('another_student')
        assigned_student.first_name = 'Ariana'
        assigned_student.save(update_fields=('first_name',))
        assigned_student.profile.teacher = teacher
        assigned_student.profile.save(update_fields=('teacher',))
        self.client.force_login(teacher)

        response = self.client.get(
            reverse('teacher_student_suggestions'),
            {'q': 'A'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            'suggestions': [{
                'value': 'April Garcia',
                'label': 'April Garcia (@april_student)',
            }],
        })
        response = self.client.get(
            reverse('teacher_students'),
            {'query': 'April Garcia'},
        )
        self.assertContains(response, 'april_student')
        self.assertEqual(len(response.context['search_results']), 1)

    def test_student_cannot_read_teacher_search_suggestions(self):
        student = self.create_user('student')
        self.client.force_login(student)

        response = self.client.get(
            reverse('teacher_student_suggestions'),
            {'q': 'A'},
        )

        self.assertEqual(response.status_code, 302)

    def test_student_cannot_manage_roster(self):
        student = self.create_user('student')
        self.client.force_login(student)

        response = self.client.get(reverse('teacher_students'))

        self.assertEqual(response.status_code, 302)


class ErrorPageTests(TestCase):
    @override_settings(DEBUG=False)
    def test_nonexistent_quest_id_returns_custom_404(self):
        learner = User.objects.create_user(
            username='missing_quest_learner',
            password='Safe-Test-Password-519!',
        )
        UserProfile.objects.create(
            user=learner,
            role='STUDENT',
            grade_level=3,
        )
        self.client.force_login(learner)

        response = self.client.get(reverse('quest_play', args=[999999]))

        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, '404.html')

    @override_settings(DEBUG=False, ROOT_URLCONF=__name__)
    def test_custom_500_page_is_rendered(self):
        self.client.raise_request_exception = False

        response = self.client.get('/__test-error__/')

        self.assertEqual(response.status_code, 500)
        self.assertContains(response, 'Something went wrong', status_code=500)
        self.assertNotContains(response, 'Traceback', status_code=500)


