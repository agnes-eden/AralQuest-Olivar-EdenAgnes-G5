from django.contrib import admin

from .models import LearningQuest, QuestAttempt, QuestQuestion, QuestSubmission, UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'role', 'teacher', 'grade_level', 'school_name')
    list_filter = ('role', 'grade_level')
    search_fields = ('user__username', 'user__email', 'school_name')


@admin.register(LearningQuest)
class LearningQuestAdmin(admin.ModelAdmin):
    list_display = ('title', 'subject', 'grade_level', 'creator', 'is_published')
    list_filter = ('subject', 'grade_level', 'is_published')
    search_fields = ('title', 'creator__username')


@admin.register(QuestQuestion)
class QuestQuestionAdmin(admin.ModelAdmin):
    list_display = ('quest', 'position', 'question')
    list_filter = ('quest__subject', 'quest__grade_level')
    search_fields = ('quest__title', 'story', 'question')


@admin.register(QuestSubmission)
class QuestSubmissionAdmin(admin.ModelAdmin):
    list_display = ('quest', 'learner', 'submitted_at')
    list_filter = ('quest__subject', 'quest__grade_level')
    search_fields = ('quest__title', 'learner__username')


@admin.register(QuestAttempt)
class QuestAttemptAdmin(admin.ModelAdmin):
    list_display = ('quest', 'question', 'learner', 'is_correct', 'updated_at')
    list_filter = ('is_correct',)
    search_fields = ('quest__title', 'learner__username')
