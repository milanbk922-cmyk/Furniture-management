from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from .forms import OrderForm
from .models import Order
from employees.models import Employee
from django.contrib.auth.decorators import login_required

# Create your views here.
@login_required
def order_list(request):
    orders = Order.objects.all().order_by("-order_date")
    return render(request, "orders/order.html", {"orders":orders})

@login_required
def order_create(request):
    form = OrderForm()
    employees = Employee.objects.all()
    if request.method == 'POST':
        form = OrderForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect("order_list")
        else:
            print(form.errors)
    return render(request, "orders/order_form.html", {'form':form, 'employees':employees})

@login_required
def order_detail(request, pk):
    order = get_object_or_404(Order,pk=pk)
    if request.method == "POST" and "update_status" in request.POST:
        new_status = request.POST.get("status")
        # Get valid status directly from the Order model
        valid_statuses = dict(
            Order._meta.get_field("status").choices
        )
        if new_status in valid_statuses:
            order.status = new_status
            order.save(update_fields=["status"])
            messages.success(request, "Order status updated successfully!")
        else:
            messages.error(request, "Envalid order status.")

        return redirect("order_detail", pk=order.pk)
    return render(request, 
                  "orders/order_detail.html",
                  {'order':order,
                   "status_choices":Order._meta.get_field("status").choices,
                   })

@login_required
def order_edit(request, pk):
    order = get_object_or_404(Order, pk=pk)
    employees = Employee.objects.all()
    if request.method == 'POST':
        form = OrderForm(request.POST, instance=order)
        if form.is_valid():
            form.save()
            return redirect("order_detail", pk=order.pk)
    else:
        form = OrderForm(instance=order)
    return render(request, 'orders/order_edit.html' , {'form':form, 'order':order, 'employees':employees})