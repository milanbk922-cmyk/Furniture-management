from django.shortcuts import render, get_object_or_404, redirect
from .forms import EmployeeForm
from .models import Employee
from django.contrib.auth.decorators import login_required
# Create your views here.
@login_required
def employee_list(request):
    employees = Employee.objects.all().order_by("-status","-joining_date")
    return render(request, "employees/employee.html", {"employees":employees})

@login_required
def employee_create(request):
    form = EmployeeForm()
    if request.method == 'POST':
        form = EmployeeForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
    return render(request, "employees/employee_form.html", {'form':form})

@login_required
def employee_detail(request, pk):
    employee = get_object_or_404(Employee,pk=pk)
    total_orders = employee.orders.count()
    context = {
        "employee":employee,
        "total_orders":total_orders,
    }
    return render(request, "employees/employee_detail.html", context)

@login_required
def employee_edit(request, pk):
    employee = get_object_or_404(Employee, pk=pk)
    if request.method == 'POST':
        form = EmployeeForm(request.POST, request.FILES, instance=employee)
        if form.is_valid():
            form.save()
            return redirect("employee_detail", employee.pk)
    else:
        form = EmployeeForm(instance=employee)
    return render(request,'employees/employee_edit.html' , {'form':form, 'employee':employee})
