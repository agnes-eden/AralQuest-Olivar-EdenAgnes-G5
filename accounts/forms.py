from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.forms import inlineformset_factory

from .models import LearningQuest, QuestQuestion, UserProfile


class RegistrationForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'email', 'first_name', 'last_name')

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError('A user with that username already exists.')
        return username

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with that email already exists.')
        return email


class UserDetailsForm(forms.ModelForm):
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('An account with that email already exists.')
        return email


class UserProfileForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ('grade_level', 'school_name', 'avatar')


class StudentSearchForm(forms.Form):
    query = forms.CharField(
        label='Search students',
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={
            'list': 'student-suggestions',
            'autocomplete': 'off',
        }),
    )


class LearningQuestForm(forms.ModelForm):
    class Meta:
        model = LearningQuest
        fields = (
            'title',
            'subject',
            'grade_level',
            'max_attempts',
        )
        labels = {
            'max_attempts': 'Allowed attempts',
        }
        help_texts = {
            'max_attempts': 'Enter 0 for unlimited attempts.',
        }
        widgets = {
            'max_attempts': forms.NumberInput(attrs={'min': 0}),
        }


class QuestQuestionForm(forms.ModelForm):
    class Meta:
        model = QuestQuestion
        fields = (
            'story',
            'image',
            'question',
            'choice_a',
            'choice_b',
            'choice_c',
            'choice_d',
            'correct_answer',
        )
        widgets = {
            'story': forms.Textarea(attrs={'rows': 4}),
            'question': forms.Textarea(attrs={'rows': 3}),
        }

    def clean(self):
        cleaned_data = super().clean()
        seen_choices = set()
        for field_name in ('choice_a', 'choice_b', 'choice_c', 'choice_d'):
            choice = cleaned_data.get(field_name)
            if not choice:
                continue
            normalized_choice = choice.strip().casefold()
            if normalized_choice in seen_choices:
                self.add_error(field_name, 'Each answer choice must be different.')
            else:
                seen_choices.add(normalized_choice)
        return cleaned_data


QuestQuestionFormSet = inlineformset_factory(
    LearningQuest,
    QuestQuestion,
    form=QuestQuestionForm,
    extra=0,
    min_num=1,
    validate_min=True,
)


class QuestSubmissionForm(forms.Form):
    def __init__(self, *args, questions, **kwargs):
        super().__init__(*args, **kwargs)
        self.question_fields = {}
        for question in questions:
            field_name = f'question_{question.pk}'
            self.fields[field_name] = forms.ChoiceField(
                label='Choose your answer',
                choices=question.answer_options(),
                widget=forms.RadioSelect,
            )
            self.question_fields[question.pk] = self[field_name]
